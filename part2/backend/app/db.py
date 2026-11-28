"""SQLite WAL-mode storage schema and atomic persistence helpers."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS stores (
    store_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS keywords (
    keyword TEXT PRIMARY KEY,
    monthly_searches INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS crawl_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    base_url TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS crawl_slices (
    store_id TEXT NOT NULL,
    keyword TEXT NOT NULL,
    day TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    expected_total INTEGER,
    pages_fetched INTEGER NOT NULL DEFAULT 0,
    max_page_expected INTEGER,
    response_store_id TEXT,
    store_mismatch INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (store_id, keyword, day),
    FOREIGN KEY (store_id) REFERENCES stores(store_id),
    FOREIGN KEY (keyword) REFERENCES keywords(keyword)
);

CREATE TABLE IF NOT EXISTS crawl_pages (
    store_id TEXT NOT NULL,
    keyword TEXT NOT NULL,
    day TEXT NOT NULL,
    page INTEGER NOT NULL,
    status TEXT NOT NULL,
    http_status INTEGER,
    response_store_id TEXT,
    total INTEGER,
    has_next INTEGER,
    item_count INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    error_detail TEXT,
    raw_json TEXT,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (store_id, keyword, day, page),
    FOREIGN KEY (store_id, keyword, day) REFERENCES crawl_slices(store_id, keyword, day)
);

CREATE TABLE IF NOT EXISTS serp_results (
    store_id TEXT NOT NULL,
    response_store_id TEXT NOT NULL,
    keyword TEXT NOT NULL,
    day TEXT NOT NULL,
    page INTEGER NOT NULL,
    position INTEGER NOT NULL,
    product_id TEXT NOT NULL,
    title TEXT NOT NULL,
    brand TEXT NOT NULL,
    price INTEGER NOT NULL,
    mrp INTEGER NOT NULL,
    in_stock INTEGER NOT NULL,
    sponsored INTEGER NOT NULL,
    is_store_mismatch INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (store_id, keyword, day, position),
    FOREIGN KEY (store_id, keyword, day) REFERENCES crawl_slices(store_id, keyword, day)
);

CREATE INDEX IF NOT EXISTS idx_serp_brand_day ON serp_results(brand, day);
CREATE INDEX IF NOT EXISTS idx_serp_kw_day ON serp_results(keyword, day);
CREATE INDEX IF NOT EXISTS idx_serp_store_day ON serp_results(store_id, day);
CREATE INDEX IF NOT EXISTS idx_serp_pos_mismatch ON serp_results(position, is_store_mismatch, store_id, keyword, day);
CREATE INDEX IF NOT EXISTS idx_slices_status ON crawl_slices(status);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect_db(db_path: Path, *, read_only: bool = False) -> sqlite3.Connection:
    """Open SQLite connection configured for WAL mode and safe concurrency."""
    if not read_only:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA foreign_keys=ON;")
    else:
        uri = f"file:{db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=15.0, isolation_level=None)
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA query_only=ON;")
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise


def init_db(db_path: Path) -> None:
    with connect_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)


def upsert_dimensions(
    conn: sqlite3.Connection,
    stores: list[dict[str, Any]],
    keywords: list[dict[str, Any]],
    days: list[str],
) -> int:
    """Upsert stores/keywords and seed any missing (store, keyword, day) crawl slices."""
    now = utc_now()
    with transaction(conn):
        conn.executemany(
            """
            INSERT INTO stores (store_id, name, city, lat, lng)
            VALUES (:store_id, :name, :city, :lat, :lng)
            ON CONFLICT(store_id) DO UPDATE SET
                name = excluded.name,
                city = excluded.city,
                lat = excluded.lat,
                lng = excluded.lng
            """,
            stores,
        )
        conn.executemany(
            """
            INSERT INTO keywords (keyword, monthly_searches)
            VALUES (:keyword, :monthly_searches)
            ON CONFLICT(keyword) DO UPDATE SET
                monthly_searches = excluded.monthly_searches
            """,
            keywords,
        )
        slice_rows = [
            (s["store_id"], kw["keyword"], day, now)
            for s in stores
            for kw in keywords
            for day in days
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO crawl_slices (store_id, keyword, day, status, updated_at)
            VALUES (?, ?, ?, 'pending', ?)
            """,
            slice_rows,
        )
    return len(slice_rows)


def reset_stale_in_progress(conn: sqlite3.Connection) -> int:
    """Reset any interrupted in-progress slices back to pending so resume picks them up."""
    now = utc_now()
    with transaction(conn):
        cur = conn.execute(
            "UPDATE crawl_slices SET status = 'pending', updated_at = ? WHERE status = 'in_progress'",
            (now,),
        )
    return cur.rowcount


def mark_slice_in_progress(conn: sqlite3.Connection, store_id: str, keyword: str, day: str) -> None:
    with transaction(conn):
        conn.execute(
            """
            UPDATE crawl_slices
            SET status = 'in_progress', updated_at = ?
            WHERE store_id = ? AND keyword = ? AND day = ?
            """,
            (utc_now(), store_id, keyword, day),
        )


def get_pending_slices(
    conn: sqlite3.Connection, *, retry_failed: bool = False
) -> list[tuple[str, str, str]]:
    statuses = ("pending", "in_progress")
    if retry_failed:
        statuses = ("pending", "in_progress", "failed", "partial")
    placeholders = ",".join("?" for _ in statuses)
    rows = conn.execute(
        f"""
        SELECT store_id, keyword, day
        FROM crawl_slices
        WHERE status IN ({placeholders})
        ORDER BY day ASC, store_id ASC, keyword ASC
        """,
        statuses,
    ).fetchall()
    return [(r["store_id"], r["keyword"], r["day"]) for r in rows]


def get_completed_pages_for_slice(
    conn: sqlite3.Connection, store_id: str, keyword: str, day: str
) -> dict[int, sqlite3.Row]:
    rows = conn.execute(
        """
        SELECT page, status, total, has_next, response_store_id, item_count
        FROM crawl_pages
        WHERE store_id = ? AND keyword = ? AND day = ?
        ORDER BY page ASC
        """,
        (store_id, keyword, day),
    ).fetchall()
    return {int(r["page"]): r for r in rows}


def save_page_result(
    conn: sqlite3.Connection,
    *,
    requested_store_id: str,
    keyword: str,
    day: str,
    page: int,
    status: str,
    http_status: int | None,
    payload: dict[str, Any] | None,
    attempts: int,
    error_detail: str | None = None,
) -> None:
    """Persist one page outcome and any valid/mismatch SERP rows atomically."""
    now = utc_now()
    response_store_id = payload.get("store_id") if isinstance(payload, dict) else None
    total = payload.get("total") if isinstance(payload, dict) else None
    has_next = int(bool(payload.get("has_next"))) if isinstance(payload, dict) and "has_next" in payload else None
    results = payload.get("results", []) if isinstance(payload, dict) else []
    is_mismatch = int(bool(response_store_id and response_store_id != requested_store_id))
    raw_text = json.dumps(payload, ensure_ascii=False) if payload is not None else None

    with transaction(conn):
        conn.execute(
            """
            INSERT INTO crawl_pages (
                store_id, keyword, day, page, status, http_status,
                response_store_id, total, has_next, item_count,
                attempts, error_detail, raw_json, fetched_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(store_id, keyword, day, page) DO UPDATE SET
                status = excluded.status,
                http_status = excluded.http_status,
                response_store_id = excluded.response_store_id,
                total = excluded.total,
                has_next = excluded.has_next,
                item_count = excluded.item_count,
                attempts = excluded.attempts,
                error_detail = excluded.error_detail,
                raw_json = excluded.raw_json,
                fetched_at = excluded.fetched_at
            """,
            (
                requested_store_id,
                keyword,
                day,
                page,
                status,
                http_status,
                response_store_id,
                total,
                has_next,
                len(results),
                attempts,
                error_detail,
                raw_text,
                now,
            ),
        )

        if status in ("ok", "mismatch") and results:
            serp_rows = [
                (
                    requested_store_id,
                    response_store_id or requested_store_id,
                    keyword,
                    day,
                    page,
                    int(item["position"]),
                    item["product_id"],
                    item["title"],
                    item["brand"],
                    int(item["price"]),
                    int(item["mrp"]),
                    int(bool(item["in_stock"])),
                    int(bool(item["sponsored"])),
                    is_mismatch,
                )
                for item in results
            ]
            conn.executemany(
                """
                INSERT INTO serp_results (
                    store_id, response_store_id, keyword, day, page, position,
                    product_id, title, brand, price, mrp, in_stock, sponsored, is_store_mismatch
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(store_id, keyword, day, position) DO UPDATE SET
                    response_store_id = excluded.response_store_id,
                    page = excluded.page,
                    product_id = excluded.product_id,
                    title = excluded.title,
                    brand = excluded.brand,
                    price = excluded.price,
                    mrp = excluded.mrp,
                    in_stock = excluded.in_stock,
                    sponsored = excluded.sponsored,
                    is_store_mismatch = excluded.is_store_mismatch
                """,
                serp_rows,
            )


def finalize_slice(
    conn: sqlite3.Connection,
    *,
    store_id: str,
    keyword: str,
    day: str,
    status: str,
    expected_total: int | None,
    pages_fetched: int,
    max_page_expected: int | None,
    response_store_id: str | None,
    store_mismatch: bool,
    attempts: int,
    last_error: str | None,
) -> None:
    with transaction(conn):
        conn.execute(
            """
            UPDATE crawl_slices
            SET status = ?,
                expected_total = ?,
                pages_fetched = ?,
                max_page_expected = ?,
                response_store_id = ?,
                store_mismatch = ?,
                attempts = ?,
                last_error = ?,
                updated_at = ?
            WHERE store_id = ? AND keyword = ? AND day = ?
            """,
            (
                status,
                expected_total,
                pages_fetched,
                max_page_expected,
                response_store_id,
                int(store_mismatch),
                attempts,
                last_error,
                utc_now(),
                store_id,
                keyword,
                day,
            ),
        )


def start_crawl_run(conn: sqlite3.Connection, base_url: str) -> int:
    now = utc_now()
    with transaction(conn):
        conn.execute(
            "UPDATE crawl_runs SET status = 'interrupted', finished_at = ? WHERE status = 'running'",
            (now,),
        )
        cur = conn.execute(
            "INSERT INTO crawl_runs (started_at, status, base_url) VALUES (?, 'running', ?)",
            (now, base_url),
        )
    return int(cur.lastrowid)


def finish_crawl_run(conn: sqlite3.Connection, run_id: int, status: str, notes: str = "") -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE crawl_runs SET finished_at = ?, status = ?, notes = ? WHERE run_id = ?",
            (utc_now(), status, notes, run_id),
        )


def get_crawl_progress(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT status, COUNT(*) AS cnt FROM crawl_slices GROUP BY status"
    ).fetchall()
    counts = {r["status"]: int(r["cnt"]) for r in rows}
    total_serps = int(conn.execute("SELECT COUNT(*) FROM serp_results").fetchone()[0])
    total_pages = int(conn.execute("SELECT COUNT(*) FROM crawl_pages").fetchone()[0])
    return {
        "slice_counts": counts,
        "total_slices": sum(counts.values()),
        "total_pages_recorded": total_pages,
        "total_serp_rows": total_serps,
    }
