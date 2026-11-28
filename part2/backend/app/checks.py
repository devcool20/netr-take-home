"""Data quality, alias detection, and coverage trust checks for QuickShelf."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from collections import defaultdict
from typing import Any

from .db import connect_db
from .config import get_settings


_CHECKS_LOCK = threading.RLock()
_ALIAS_CACHE: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
_TRUST_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def get_db_version_key(conn: sqlite3.Connection) -> tuple[Any, ...] | None:
    """Return a fast, collision-free cache key for file-backed DBs, or None for :memory:."""
    db_file = ""
    for row in conn.execute("PRAGMA database_list").fetchall():
        if row[1] == "main":
            db_file = str(row[2] or "")
            break
    if not db_file:
        return None
    db_mtime = 0
    wal_mtime = 0
    try:
        db_mtime = os.stat(db_file).st_mtime_ns
    except OSError:
        pass
    try:
        wal_mtime = os.stat(f"{db_file}-wal").st_mtime_ns
    except OSError:
        pass
    stats_row = conn.execute(
        "SELECT "
        "(SELECT COUNT(*) FROM serp_results), "
        "(SELECT COUNT(*) FROM crawl_slices), "
        "(SELECT COUNT(*) FROM stores), "
        "(SELECT COALESCE(MAX(updated_at), '') FROM crawl_slices)"
    ).fetchone()
    return (
        os.path.normcase(os.path.abspath(db_file)),
        db_mtime,
        wal_mtime,
        int(stats_row[0]),
        int(stats_row[1]),
        int(stats_row[2]),
        str(stats_row[3]),
    )


def _detect_duplicate_store_aliases(
    conn: sqlite3.Connection,
    ver_key: tuple[Any, ...] | None = None,
) -> list[dict[str, Any]]:
    """Detect stores returning identical SERP rankings across all measured slices."""
    if ver_key is None:
        ver_key = get_db_version_key(conn)
    if ver_key is not None:
        with _CHECKS_LOCK:
            cached = _ALIAS_CACHE.get(ver_key)
            if cached is not None:
                return cached

    stores = conn.execute(
        "SELECT store_id, name, city, lat, lng FROM stores ORDER BY store_id ASC"
    ).fetchall()

    by_sig: dict[str, list[sqlite3.Row]] = defaultdict(list)
    sig_hashes: dict[str, str] = {}
    row_counts: dict[str, int] = {}

    for st in stores:
        sid = st["store_id"]
        cur = conn.execute(
            """
            SELECT keyword, day, position, product_id, in_stock, sponsored
            FROM serp_results
            WHERE store_id = ?
            ORDER BY day ASC, keyword ASC, position ASC
            """,
            (sid,),
        )
        cur.row_factory = None
        rows = cur.fetchall()
        row_counts[sid] = len(rows)
        if not rows:
            continue
        h = hashlib.sha256()
        h.update(
            "".join(
                f"{r[0]}|{r[1]}|{r[2]}|{r[3]}|{r[4]}|{r[5]}\n" for r in rows
            ).encode()
        )
        digest = h.hexdigest()
        by_sig[digest].append(st)
        sig_hashes[sid] = digest

    aliases: list[dict[str, Any]] = []
    for digest, group in by_sig.items():
        if len(group) <= 1:
            continue
        canonical = group[0]
        for dup in group[1:]:
            same_coords = (
                abs(float(canonical["lat"]) - float(dup["lat"])) < 1e-6
                and abs(float(canonical["lng"]) - float(dup["lng"])) < 1e-6
            )
            aliases.append(
                {
                    "canonical_store_id": canonical["store_id"],
                    "canonical_name": canonical["name"],
                    "alias_store_id": dup["store_id"],
                    "alias_name": dup["name"],
                    "city": dup["city"],
                    "identical_coords": same_coords,
                    "matching_serp_rows": row_counts[dup["store_id"]],
                    "signature_sha256": digest[:16],
                    "action": f"Excluded {dup['store_id']} from city and overall aggregations",
                }
            )
    if ver_key is not None:
        with _CHECKS_LOCK:
            _ALIAS_CACHE[ver_key] = aliases
    return aliases


def run_trust_checks(conn: sqlite3.Connection) -> dict[str, Any]:
    """Audit crawled data and separate valid Top-8 coverage from unmeasured Pages 2-3."""
    ver_key = get_db_version_key(conn)
    if ver_key is not None:
        with _CHECKS_LOCK:
            cached = _TRUST_CACHE.get(ver_key)
            if cached is not None:
                return cached

    aliases = _detect_duplicate_store_aliases(conn, ver_key=ver_key)
    excluded_store_ids = sorted({a["alias_store_id"] for a in aliases})

    all_stores = [dict(r) for r in conn.execute("SELECT * FROM stores ORDER BY store_id").fetchall()]
    all_keywords = [dict(r) for r in conn.execute("SELECT * FROM keywords ORDER BY monthly_searches DESC").fetchall()]
    days = [r["day"] for r in conn.execute("SELECT DISTINCT day FROM crawl_slices ORDER BY day").fetchall()]

    slices = conn.execute(
        """
        SELECT cs.store_id, st.name AS store_name, st.city, cs.keyword, cs.day,
               cs.status, cs.expected_total, cs.pages_fetched, cs.max_page_expected,
               cs.response_store_id, cs.store_mismatch, cs.last_error,
               p1.status AS p1_status, p1.http_status AS p1_http_status,
               p2.status AS p2_status, p2.http_status AS p2_http_status,
               p3.status AS p3_status, p3.http_status AS p3_http_status
        FROM crawl_slices cs
        JOIN stores st ON st.store_id = cs.store_id
        LEFT JOIN crawl_pages p1 ON p1.store_id = cs.store_id AND p1.keyword = cs.keyword AND p1.day = cs.day AND p1.page = 1
        LEFT JOIN crawl_pages p2 ON p2.store_id = cs.store_id AND p2.keyword = cs.keyword AND p2.day = cs.day AND p2.page = 2
        LEFT JOIN crawl_pages p3 ON p3.store_id = cs.store_id AND p3.keyword = cs.keyword AND p3.day = cs.day AND p3.page = 3
        ORDER BY cs.day, cs.store_id, cs.keyword
        """
    ).fetchall()

    excluded_set = set(excluded_store_ids)
    dedup_slices = [s for s in slices if s["store_id"] not in excluded_set]

    complete_non_empty = 0
    legitimate_empty = 0
    partial_top8_valid = 0
    top8_unmeasured = 0
    mismatch_count = 0
    failed_count = 0

    partial_groups: dict[tuple[str, str], dict[str, Any]] = {}
    unmeasured_slices: list[dict[str, Any]] = []
    mismatch_slices: list[dict[str, Any]] = []
    empty_groups: dict[tuple[str, str], set[str]] = defaultdict(set)

    for s in dedup_slices:
        status = s["status"]
        p1_ok = s["p1_status"] == "ok" and not s["store_mismatch"]
        if s["store_mismatch"] or status == "mismatch":
            mismatch_count += 1
            top8_unmeasured += 1
            mismatch_slices.append(
                {
                    "store_id": s["store_id"],
                    "keyword": s["keyword"],
                    "day": s["day"],
                    "response_store_id": s["response_store_id"],
                }
            )
            continue

        if status == "complete":
            if s["expected_total"] == 0:
                legitimate_empty += 1
                empty_groups[(s["keyword"], s["city"])].add(s["store_id"])
            else:
                complete_non_empty += 1
        elif status == "partial" and p1_ok:
            partial_top8_valid += 1
            err_key = (s["day"], s["last_error"] or "partial_pagination_error")
            grp = partial_groups.setdefault(
                err_key,
                {
                    "day": s["day"],
                    "error": s["last_error"] or "partial_pagination_error",
                    "stores": set(),
                    "store_counts": defaultdict(int),
                    "store_names": {},
                    "keywords": set(),
                    "slice_count": 0,
                    "top8_page1_valid": True,
                    "pages_2_3_valid": False,
                },
            )
            grp["stores"].add(s["store_id"])
            grp["store_counts"][s["store_id"]] += 1
            grp["store_names"][s["store_id"]] = s["store_name"]
            grp["keywords"].add(s["keyword"])
            grp["slice_count"] += 1
        else:
            top8_unmeasured += 1
            if status == "failed":
                failed_count += 1
            unmeasured_slices.append(
                {
                    "store_id": s["store_id"],
                    "keyword": s["keyword"],
                    "day": s["day"],
                    "status": status,
                    "last_error": s["last_error"],
                }
            )

    total_raw_slices = len(slices)
    total_dedup = len(dedup_slices)
    top8_measured = complete_non_empty + legitimate_empty + partial_top8_valid
    full_serp_measured = complete_non_empty + legitimate_empty

    top8_cov_pct = round(100.0 * top8_measured / total_dedup, 2) if total_dedup else 0.0
    full_serp_cov_pct = round(100.0 * full_serp_measured / total_dedup, 2) if total_dedup else 0.0

    partial_details = [
        {
            "day": g["day"],
            "error": g["error"],
            "slice_count": g["slice_count"],
            "stores": sorted(g["stores"]),
            "store_details": [
                {
                    "store_id": sid,
                    "store_name": g["store_names"].get(sid, sid),
                    "slice_count": g["store_counts"][sid],
                }
                for sid in sorted(g["stores"])
            ],
            "keywords_count": len(g["keywords"]),
            "keywords": sorted(g["keywords"]),
            "top8_page1_valid": g["top8_page1_valid"],
            "pages_2_3_valid": g["pages_2_3_valid"],
            "note": (
                f"Page 1 (positions 1-8) succeeded and is included in Top-8 metrics; "
                f"Pages 2-3 failed ({g['error']}) and are excluded from full-SERP depth."
            ),
        }
        for g in sorted(partial_groups.values(), key=lambda x: x["day"])
    ]

    legitimate_empty_details = [
        {
            "keyword": kw,
            "city": city,
            "stores": sorted(sids),
            "slice_count": len(sids) * len(days) if days else 0,
            "note": "API returned valid response with total=0 (no catalog items for this keyword/city); not a crawl failure.",
        }
        for (kw, city), sids in sorted(empty_groups.items())
    ]

    issues_found: list[str] = []
    if aliases:
        alias_desc = ", ".join(f"{a['alias_store_id']}={a['canonical_store_id']}" for a in aliases)
        issues_found.append(f"Duplicate store alias detected and excluded from aggregations: {alias_desc}")
    if partial_top8_valid:
        issues_found.append(
            f"{partial_top8_valid} slices had Pages 2-3 fail (502) while Page 1 (Top-8) succeeded"
        )
    if mismatch_count:
        issues_found.append(f"{mismatch_count} slices had store_id mismatches")
    if top8_unmeasured - mismatch_count > 0:
        issues_found.append(f"{top8_unmeasured - mismatch_count} slices failed Page 1 / remain unmeasured")

    if top8_unmeasured == 0 and not aliases and partial_top8_valid == 0:
        trust_status = "healthy"
    elif top8_unmeasured == 0:
        trust_status = "trusted_with_caveats"
    else:
        trust_status = "degraded"

    report = {
        "trust_status": trust_status,
        "summary_headline": (
            f"Top-8 (Page 1) is {top8_cov_pct}% measured across {total_dedup} deduplicated store-keyword-days; "
            f"Full-SERP (Pages 1-3) is {full_serp_cov_pct}% measured "
            f"({partial_top8_valid} partial slices on Pages 2-3, {len(excluded_store_ids)} duplicate alias excluded)."
        ),
        "dimensions": {
            "raw_stores_count": len(all_stores),
            "active_dedup_stores_count": len(all_stores) - len(excluded_store_ids),
            "keywords_count": len(all_keywords),
            "days_count": len(days),
            "day_range": [days[0], days[-1]] if days else [],
        },
        "coverage": {
            "raw_slices_total": total_raw_slices,
            "dedup_slices_total": total_dedup,
            "complete_non_empty_slices": complete_non_empty,
            "legitimate_empty_slices": legitimate_empty,
            "partial_page1_valid_slices": partial_top8_valid,
            "top8_unmeasured_slices": top8_unmeasured,
            "failed_slices": failed_count,
            "store_mismatch_slices": mismatch_count,
            "top8_coverage_pct": top8_cov_pct,
            "full_serp_coverage_pct": full_serp_cov_pct,
        },
        "duplicate_aliases": aliases,
        "excluded_store_ids": excluded_store_ids,
        "partial_page2_3_failures": partial_details,
        "store_mismatches": mismatch_slices,
        "unmeasured_top8_slices": unmeasured_slices,
        "legitimate_empty_slices": legitimate_empty_details,
        "issues_found": issues_found,
    }
    if ver_key is not None:
        with _CHECKS_LOCK:
            if len(_TRUST_CACHE) >= 8:
                _TRUST_CACHE.clear()
            _TRUST_CACHE[ver_key] = report
    return report


def main() -> int:
    import json

    settings = get_settings()
    conn = connect_db(settings.db_path, read_only=True)
    try:
        report = run_trust_checks(conn)
    finally:
        conn.close()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
