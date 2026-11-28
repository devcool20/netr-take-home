"""Resumable async crawler for the QuickShelf API with SQLite WAL checkpointing."""

from __future__ import annotations

import argparse
import asyncio
import math
import random
import signal
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from .config import get_settings
from .db import (
    connect_db,
    finalize_slice,
    finish_crawl_run,
    get_completed_pages_for_slice,
    get_crawl_progress,
    get_pending_slices,
    init_db,
    mark_slice_in_progress,
    reset_stale_in_progress,
    save_page_result,
    start_crawl_run,
    upsert_dimensions,
)

DEFAULT_DAYS = [f"2026-11-{d:02d}" for d in range(1, 15)]
PAGE_SIZE = 8
MAX_PAGES = 3


class AsyncTokenBucket:
    """Async token bucket rate limiter with shared 429 cooldown support."""

    def __init__(self, rate: float = 11.2, burst: int = 8) -> None:
        self.rate = rate
        self.cap = float(burst)
        self.tokens = float(burst)
        self.updated_at = time.monotonic()
        self.cooldown_until = 0.0
        self._lock = asyncio.Lock()

    async def backoff_for(self, seconds: float) -> None:
        async with self._lock:
            target = time.monotonic() + max(0.2, seconds)
            if target > self.cooldown_until:
                self.cooldown_until = target
            self.tokens = 0.0

    async def acquire(self) -> None:
        while True:
            async with self._lock:
                now = time.monotonic()
                if now < self.cooldown_until:
                    wait_s = self.cooldown_until - now
                else:
                    self.tokens = min(self.cap, self.tokens + (now - self.updated_at) * self.rate)
                    self.updated_at = now
                    if self.tokens >= 1.0:
                        self.tokens -= 1.0
                        return
                    wait_s = (1.0 - self.tokens) / self.rate
            await asyncio.sleep(min(wait_s, 1.0))


@dataclass
class CrawlerConfig:
    base_url: str
    db_path: Path
    concurrency: int = 10
    rate_limit: float = 11.2
    burst: int = 8
    max_attempts: int = 5
    timeout_s: float = 15.0
    retry_failed: bool = False
    limit: int | None = None


@dataclass
class CrawlStats:
    slices_processed: int = 0
    pages_fetched: int = 0
    pages_skipped_resume: int = 0
    soft_failures_retried: int = 0
    rate_limits_429: int = 0
    server_errors_retried: int = 0
    permanent_page_failures: int = 0
    store_mismatches: int = 0


def _validate_search_payload(payload: Any) -> tuple[bool, str | None]:
    if not isinstance(payload, dict):
        return False, "non_dict_payload"
    if "total" not in payload or not isinstance(payload["total"], int):
        return False, "soft_fail_missing_total"
    if "results" not in payload or not isinstance(payload["results"], list):
        return False, "missing_results_list"
    return True, None


async def _fetch_page_with_retries(
    client: httpx.AsyncClient,
    limiter: AsyncTokenBucket,
    *,
    base_url: str,
    store_id: str,
    keyword: str,
    day: str,
    page: int,
    max_attempts: int,
    stats: CrawlStats,
    stop_event: asyncio.Event,
) -> tuple[str, int | None, dict[str, Any] | None, int, str | None]:
    """Fetch a single search page with 429, soft-200, slow, and 5xx handling."""
    url = f"{base_url}/v1/search"
    params = {"store": store_id, "keyword": keyword, "day": day, "page": page}
    last_http: int | None = None
    last_err: str | None = None

    for attempt in range(1, max_attempts + 1):
        if stop_event.is_set():
            return "interrupted", last_http, None, attempt - 1, "interrupted"

        await limiter.acquire()
        if stop_event.is_set():
            return "interrupted", last_http, None, attempt - 1, "interrupted"

        try:
            resp = await client.get(url, params=params)
            last_http = resp.status_code
        except httpx.RequestError as exc:
            last_err = f"request_error:{type(exc).__name__}"
            await asyncio.sleep(min(0.4 * (2 ** (attempt - 1)), 4.0))
            continue

        if resp.status_code == 429:
            stats.rate_limits_429 += 1
            retry_after = float(resp.headers.get("Retry-After", "1"))
            await limiter.backoff_for(retry_after + random.uniform(0.05, 0.25))
            last_err = "rate_limited_429"
            continue

        if resp.status_code >= 500:
            stats.server_errors_retried += 1
            last_err = f"http_{resp.status_code}"
            await asyncio.sleep(min(0.25 * (2 ** (attempt - 1)), 2.5) + random.uniform(0, 0.15))
            continue

        if resp.status_code != 200:
            return "http_error", resp.status_code, None, attempt, f"http_{resp.status_code}"

        try:
            payload = resp.json()
        except ValueError:
            last_err = "invalid_json"
            await asyncio.sleep(0.25)
            continue

        valid, reason = _validate_search_payload(payload)
        if not valid:
            stats.soft_failures_retried += 1
            last_err = reason
            await asyncio.sleep(min(0.2 * attempt, 1.0))
            continue

        resp_store = payload.get("store_id")
        if resp_store != store_id:
            return "mismatch", 200, payload, attempt, f"store_mismatch:{resp_store}"

        return "ok", 200, payload, attempt, None

    return "http_error", last_http, None, max_attempts, last_err or "max_attempts_exhausted"


async def run_crawl(cfg: CrawlerConfig, *, days: list[str] | None = None) -> CrawlStats:
    """Run or resume the QuickShelf crawl until all pending slices settle or interrupted."""
    target_days = days or DEFAULT_DAYS
    init_db(cfg.db_path)
    conn = connect_db(cfg.db_path)
    stats = CrawlStats()
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            # Windows ProactorEventLoop does not support add_signal_handler.
            signal.signal(sig, lambda *_: stop_event.set())

    run_id = start_crawl_run(conn, cfg.base_url)
    run_status = "completed"

    try:
        async with httpx.AsyncClient(
            timeout=cfg.timeout_s,
            limits=httpx.Limits(max_connections=cfg.concurrency + 6, max_keepalive_connections=cfg.concurrency),
        ) as client:
            r_stores = await client.get(f"{cfg.base_url}/v1/stores")
            r_stores.raise_for_status()
            stores = r_stores.json()["stores"]

            r_kws = await client.get(f"{cfg.base_url}/v1/keywords")
            r_kws.raise_for_status()
            keywords = r_kws.json()["keywords"]

            upsert_dimensions(conn, stores, keywords, target_days)
            reset_stale_in_progress(conn)

            pending = get_pending_slices(conn, retry_failed=cfg.retry_failed)
            if cfg.limit is not None:
                pending = pending[: cfg.limit]

            print(
                f"Crawl run #{run_id}: {len(pending)} slices pending "
                f"({len(stores)} stores × {len(keywords)} keywords × {len(target_days)} days)"
            )
            if not pending:
                finish_crawl_run(conn, run_id, "completed", "already_complete")
                return stats

            queue: asyncio.Queue[tuple[str, str, str]] = asyncio.Queue()
            for item in pending:
                queue.put_nowait(item)

            limiter = AsyncTokenBucket(rate=cfg.rate_limit, burst=cfg.burst)

            async def worker() -> None:
                while not stop_event.is_set():
                    try:
                        store_id, keyword, day = queue.get_nowait()
                    except asyncio.QueueEmpty:
                        return

                    try:
                        await _process_slice(
                            conn=conn,
                            client=client,
                            limiter=limiter,
                            cfg=cfg,
                            store_id=store_id,
                            keyword=keyword,
                            day=day,
                            stats=stats,
                            stop_event=stop_event,
                        )
                    finally:
                        queue.task_done()

            workers = [asyncio.create_task(worker()) for _ in range(cfg.concurrency)]
            await asyncio.gather(*workers)

            if stop_event.is_set():
                run_status = "interrupted"
    except Exception as exc:
        run_status = f"error:{type(exc).__name__}"
        raise
    finally:
        progress = get_crawl_progress(conn)
        finish_crawl_run(
            conn,
            run_id,
            run_status,
            f"slices={progress['slice_counts']} rows={progress['total_serp_rows']}",
        )
        conn.close()

    return stats


async def _process_slice(
    *,
    conn: Any,
    client: httpx.AsyncClient,
    limiter: AsyncTokenBucket,
    cfg: CrawlerConfig,
    store_id: str,
    keyword: str,
    day: str,
    stats: CrawlStats,
    stop_event: asyncio.Event,
) -> None:
    mark_slice_in_progress(conn, store_id, keyword, day)
    existing = get_completed_pages_for_slice(conn, store_id, keyword, day)

    expected_total: int | None = None
    max_page_expected: int | None = None
    response_store_id: str | None = None
    store_mismatch = False
    pages_ok = 0
    total_attempts = 0
    last_error: str | None = None
    had_page_failure = False

    page = 1
    while page <= MAX_PAGES:
        if stop_event.is_set():
            return

        cached = existing.get(page)
        if cached and cached["status"] in ("ok", "mismatch"):
            stats.pages_skipped_resume += 1
            p_status = cached["status"]
            total = cached["total"]
            has_next = bool(cached["has_next"])
            resp_store = cached["response_store_id"]
        else:
            p_status, http_code, payload, attempts, err = await _fetch_page_with_retries(
                client,
                limiter,
                base_url=cfg.base_url,
                store_id=store_id,
                keyword=keyword,
                day=day,
                page=page,
                max_attempts=cfg.max_attempts,
                stats=stats,
                stop_event=stop_event,
            )
            if p_status == "interrupted":
                return

            total_attempts += attempts
            save_page_result(
                conn,
                requested_store_id=store_id,
                keyword=keyword,
                day=day,
                page=page,
                status=p_status,
                http_status=http_code,
                payload=payload,
                attempts=attempts,
                error_detail=err,
            )
            if p_status in ("ok", "mismatch") and payload is not None:
                stats.pages_fetched += 1
                total = int(payload["total"])
                has_next = bool(payload.get("has_next"))
                resp_store = payload.get("store_id")
            else:
                had_page_failure = True
                last_error = err
                stats.permanent_page_failures += 1
                break

        pages_ok += 1
        if expected_total is None and total is not None:
            expected_total = int(total)
            max_page_expected = 1 if expected_total == 0 else min(MAX_PAGES, math.ceil(expected_total / PAGE_SIZE))
        if resp_store:
            response_store_id = resp_store
        if p_status == "mismatch":
            store_mismatch = True

        if not has_next or (expected_total == 0):
            break
        page += 1

    if stop_event.is_set():
        return

    if store_mismatch:
        final_status = "mismatch"
        stats.store_mismatches += 1
        last_error = f"store_mismatch:{response_store_id}"
    elif had_page_failure:
        final_status = "partial" if pages_ok > 0 else "failed"
    else:
        final_status = "complete"

    finalize_slice(
        conn,
        store_id=store_id,
        keyword=keyword,
        day=day,
        status=final_status,
        expected_total=expected_total,
        pages_fetched=pages_ok,
        max_page_expected=max_page_expected,
        response_store_id=response_store_id,
        store_mismatch=store_mismatch,
        attempts=total_attempts,
        last_error=last_error,
    )
    stats.slices_processed += 1
    if stats.slices_processed % 150 == 0:
        print(
            f"  [progress] slices={stats.slices_processed} pages={stats.pages_fetched} "
            f"soft_retries={stats.soft_failures_retried} 429s={stats.rate_limits_429} "
            f"perm_fail={stats.permanent_page_failures} mismatches={stats.store_mismatches}"
        )


def main() -> int:
    settings = get_settings()
    ap = argparse.ArgumentParser(description="Resumable QuickShelf crawler")
    ap.add_argument("--base-url", default=settings.quickshelf_base_url)
    ap.add_argument("--db", type=Path, default=settings.db_path)
    ap.add_argument("--concurrency", type=int, default=10)
    ap.add_argument("--rate", type=float, default=11.2)
    ap.add_argument("--max-attempts", type=int, default=5)
    ap.add_argument("--retry-failed", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    cfg = CrawlerConfig(
        base_url=args.base_url.rstrip("/"),
        db_path=args.db,
        concurrency=args.concurrency,
        rate_limit=args.rate,
        max_attempts=args.max_attempts,
        retry_failed=args.retry_failed,
        limit=args.limit,
    )
    stats = asyncio.run(run_crawl(cfg))
    conn = connect_db(cfg.db_path, read_only=True)
    progress = get_crawl_progress(conn)
    conn.close()
    print("Crawl finished:", stats)
    print("DB progress:", progress)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
