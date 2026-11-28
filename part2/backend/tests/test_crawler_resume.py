"""Tests for SQLite WAL schema, failure handling, and kill-and-restart resumability."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.crawler import CrawlerConfig, run_crawl  # noqa: E402
from app.db import connect_db, get_crawl_progress, init_db  # noqa: E402


class _FakeQuickShelfState:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, int]] = []
        self.soft_failed_once: set[tuple[str, str, str, int]] = set()
        self.rate_limited_once = False


def _start_fake_server(state: _FakeQuickShelfState) -> tuple[ThreadingHTTPServer, int]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

        def _send(self, code: int, body: dict, headers: dict[str, str] | None = None) -> None:
            raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            from urllib.parse import parse_qs, urlparse

            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/v1/stores":
                return self._send(
                    200,
                    {
                        "stores": [
                            {"store_id": "S01", "name": "Kora", "city": "Blr", "lat": 12.9, "lng": 77.6},
                            {"store_id": "S02", "name": "Indi", "city": "Blr", "lat": 12.97, "lng": 77.64},
                        ]
                    },
                )
            if u.path == "/v1/keywords":
                return self._send(
                    200,
                    {
                        "keywords": [
                            {"keyword": "protein bar", "monthly_searches": 92000},
                            {"keyword": "oats", "monthly_searches": 64000},
                        ]
                    },
                )
            if u.path == "/v1/search":
                store = q["store"]
                kw = q["keyword"]
                day = q["day"]
                page = int(q["page"])
                state.calls.append((store, kw, day, page))

                if not state.rate_limited_once:
                    state.rate_limited_once = True
                    return self._send(429, {"error": "rate_limited"}, {"Retry-After": "0.1"})

                # Soft 200 without `total` once on S01/protein bar/2026-11-01/page 1
                key = (store, kw, day, page)
                if key == ("S01", "protein bar", "2026-11-01", 1) and key not in state.soft_failed_once:
                    state.soft_failed_once.add(key)
                    return self._send(
                        200,
                        {"store_id": store, "keyword": kw, "day": day, "page": page, "has_next": False, "results": []},
                    )

                # Permanent 502 on S02/oats/2026-11-02 page 2
                if store == "S02" and kw == "oats" and day == "2026-11-02" and page > 1:
                    return self._send(502, {"error": "upstream_unavailable"})

                # Silent store redirect on S02/protein bar/2026-11-02
                resp_store = "S01" if (store == "S02" and kw == "protein bar" and day == "2026-11-02") else store

                if kw == "oats":
                    # 2 pages total (12 items)
                    items = [
                        {
                            "position": (page - 1) * 8 + i + 1,
                            "product_id": f"P{(page - 1) * 8 + i + 1:03d}",
                            "title": "Peakfuel Oats",
                            "brand": "Peakfuel" if i == 0 else "Brawn",
                            "price": 100,
                            "mrp": 110,
                            "in_stock": True,
                            "sponsored": (page == 1 and i == 0),
                        }
                        for i in range(8 if page == 1 else 4)
                    ]
                    return self._send(
                        200,
                        {
                            "store_id": resp_store,
                            "keyword": kw,
                            "day": day,
                            "page": page,
                            "total": 12,
                            "has_next": page == 1,
                            "results": items,
                        },
                    )

                # 1 page (total=4)
                items = [
                    {
                        "position": i + 1,
                        "product_id": f"P{i + 1:03d}",
                        "title": "Peakfuel Bar",
                        "brand": "Peakfuel" if i == 1 else "Brawn",
                        "price": 90,
                        "mrp": 100,
                        "in_stock": True,
                        "sponsored": i == 0,
                    }
                    for i in range(4)
                ]
                return self._send(
                    200,
                    {
                        "store_id": resp_store,
                        "keyword": kw,
                        "day": day,
                        "page": page,
                        "total": 4,
                        "has_next": False,
                        "results": items,
                    },
                )
            self._send(404, {"error": "not_found"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    t = Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, port


def test_wal_and_resumable_crawl(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)

    conn = connect_db(db_path)
    journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    conn.close()
    assert journal_mode.lower() == "wal"

    state = _FakeQuickShelfState()
    srv, port = _start_fake_server(state)
    days = ["2026-11-01", "2026-11-02"]
    try:
        # Phase 1: partial run (limit 3 of 8 slices) simulating early stop
        cfg_partial = CrawlerConfig(
            base_url=f"http://127.0.0.1:{port}",
            db_path=db_path,
            concurrency=2,
            rate_limit=50.0,
            burst=10,
            max_attempts=3,
            limit=3,
        )
        s1 = asyncio.run(run_crawl(cfg_partial, days=days))
        assert s1.slices_processed == 3
        assert s1.soft_failures_retried == 1
        assert s1.rate_limits_429 == 1

        calls_after_phase1 = len(state.calls)

        # Phase 2: resume remaining 5 slices without re-fetching completed 3
        cfg_full = CrawlerConfig(
            base_url=f"http://127.0.0.1:{port}",
            db_path=db_path,
            concurrency=2,
            rate_limit=50.0,
            burst=10,
            max_attempts=3,
        )
        s2 = asyncio.run(run_crawl(cfg_full, days=days))
        assert s2.slices_processed == 5
        assert len(state.calls) > calls_after_phase1

        # Verify no slice from phase 1 was re-queried
        completed_phase1 = {("S01", "oats", "2026-11-01"), ("S01", "protein bar", "2026-11-01"), ("S02", "oats", "2026-11-01")}
        phase2_calls = state.calls[calls_after_phase1:]
        assert not any((c[0], c[1], c[2]) in completed_phase1 for c in phase2_calls)

        conn = connect_db(db_path, read_only=True)
        prog = get_crawl_progress(conn)
        assert prog["total_slices"] == 8
        assert prog["slice_counts"].get("complete") == 6
        assert prog["slice_counts"].get("partial") == 1  # S02/oats/2026-11-02 502 on p2
        assert prog["slice_counts"].get("mismatch") == 1  # S02/protein bar/2026-11-02 moved to S01

        # Verify zero duplicate (store_id, keyword, day, position) rows
        dup = conn.execute(
            "SELECT COUNT(*) - COUNT(DISTINCT store_id || '|' || keyword || '|' || day || '|' || position) FROM serp_results"
        ).fetchone()[0]
        assert dup == 0
        conn.close()
    finally:
        srv.shutdown()
