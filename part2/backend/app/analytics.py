"""Peakfuel morning analytics: Top-8 SOV (Organic vs Sponsored), Top-8 DCG, Stock-First & Competitors."""

from __future__ import annotations

import math
import sqlite3
import threading
from collections import defaultdict
from typing import Any

from .checks import get_db_version_key, run_trust_checks

DCG_WEIGHTS = {pos: 1.0 / math.log2(pos + 1) for pos in range(1, 9)}

_ANALYTICS_LOCK = threading.RLock()
_TOP8_BASE_CACHE: dict[tuple[Any, ...], tuple[dict[tuple[str, str, str], dict[str, Any]], dict[tuple[str, str, str], list[dict[str, Any]]]]] = {}
_TRENDS_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_SUMMARY_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_KEYWORDS_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}
_STORES_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _cache_put(cache: dict[tuple[Any, ...], Any], key: tuple[Any, ...], value: Any, max_entries: int = 16) -> None:
    if len(cache) >= max_entries:
        cache.clear()
    cache[key] = value


def _load_all_measured_top8(
    conn: sqlite3.Connection,
    ver_key: tuple[Any, ...] | None,
) -> tuple[dict[tuple[str, str, str], dict[str, Any]], dict[tuple[str, str, str], list[dict[str, Any]]]]:
    """Load all measured non-empty Page-1 slices/rows once and cache by DB version."""
    if ver_key is not None:
        with _ANALYTICS_LOCK:
            cached = _TOP8_BASE_CACHE.get(ver_key)
            if cached is not None:
                return cached

    s_cur = conn.execute(
        """
        SELECT cs.store_id, st.name AS store_name, st.city, cs.keyword, kw.monthly_searches,
               cs.day, cs.status, cs.expected_total,
               CASE WHEN cs.expected_total >= 8 THEN 8 ELSE cs.expected_total END AS top8_slots
        FROM crawl_slices cs
        JOIN stores st ON st.store_id = cs.store_id
        JOIN keywords kw ON kw.keyword = cs.keyword
        JOIN crawl_pages p1 ON p1.store_id = cs.store_id AND p1.keyword = cs.keyword AND p1.day = cs.day AND p1.page = 1
        WHERE p1.status = 'ok' AND cs.store_mismatch = 0 AND cs.expected_total > 0
        """
    )
    s_cur.row_factory = None
    slices: dict[tuple[str, str, str], dict[str, Any]] = {}
    for sid, sname, s_city, kw, m_searches, day, status, exp_tot, t8_slots in s_cur.fetchall():
        slices[(sid, kw, day)] = {
            "store_id": sid,
            "store_name": sname,
            "city": s_city,
            "keyword": kw,
            "monthly_searches": m_searches,
            "day": day,
            "status": status,
            "expected_total": exp_tot,
            "top8_slots": t8_slots,
        }

    r_cur = conn.execute(
        """
        SELECT s.store_id, s.keyword, s.day,
               s.position, s.product_id, s.title, s.brand, s.price, s.mrp,
               s.in_stock, s.sponsored
        FROM serp_results s
        WHERE s.position <= 8 AND s.is_store_mismatch = 0
        """
    )
    r_cur.row_factory = None
    rows_by_slice: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for sid, kw, day, pos, pid, title, brand, price, mrp, in_stock, sponsored in r_cur.fetchall():
        key = (sid, kw, day)
        if key in slices:
            rows_by_slice[key].append(
                {
                    "store_id": sid,
                    "keyword": kw,
                    "day": day,
                    "position": pos,
                    "product_id": pid,
                    "title": title,
                    "brand": brand,
                    "price": price,
                    "mrp": mrp,
                    "in_stock": in_stock,
                    "sponsored": sponsored,
                }
            )

    result = (slices, dict(rows_by_slice))
    if ver_key is not None:
        with _ANALYTICS_LOCK:
            _cache_put(_TOP8_BASE_CACHE, ver_key, result, max_entries=8)
    return result


def _load_measured_top8_context(
    conn: sqlite3.Connection,
    *,
    excluded_store_ids: list[str],
    city: str | None = None,
    store_id: str | None = None,
    keyword: str | None = None,
) -> tuple[dict[tuple[str, str, str], dict[str, Any]], dict[tuple[str, str, str], list[dict[str, Any]]]]:
    """Load validly measured non-empty Top-8 slices and their Page-1 rows."""
    excluded_set = set(excluded_store_ids)
    ver_key = get_db_version_key(conn)
    all_slices, all_rows = _load_all_measured_top8(conn, ver_key)

    slices: dict[tuple[str, str, str], dict[str, Any]] = {}
    rows_by_slice: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for k, meta in all_slices.items():
        sid, kw, _day = k
        if sid in excluded_set and store_id != sid:
            continue
        if city and meta["city"] != city:
            continue
        if store_id and sid != store_id:
            continue
        if keyword and kw != keyword:
            continue
        slices[k] = meta
        rows_by_slice[k] = all_rows.get(k, [])

    return slices, rows_by_slice


def _compute_brand_kpis(
    slice_keys: list[tuple[str, str, str]],
    slices: dict[tuple[str, str, str], dict[str, Any]],
    rows_by_slice: dict[tuple[str, str, str], list[sqlite3.Row]],
    *,
    brand: str = "Peakfuel",
) -> dict[str, Any]:
    """Compute search-volume-weighted Top-8 SOV (Organic vs Sponsored), DCG, and In-Stock %."""
    total_weight = 0.0
    org_weighted = 0.0
    spon_weighted = 0.0
    dcg_weighted = 0.0
    rank_sum = 0.0
    brand_slots = 0
    brand_in_stock_slots = 0
    brand_oos_slots = 0
    org_slots = 0
    spon_slots = 0

    for key in slice_keys:
        meta = slices[key]
        top8_slots = int(meta["top8_slots"])
        if top8_slots <= 0:
            continue
        weight = float(meta["monthly_searches"])
        rows = rows_by_slice.get(key, [])

        b_org = 0
        b_spon = 0
        b_dcg = 0.0
        for r in rows:
            if r["brand"] != brand:
                continue
            pos = int(r["position"])
            brand_slots += 1
            if r["in_stock"]:
                brand_in_stock_slots += 1
            else:
                brand_oos_slots += 1
            rank_sum += pos
            b_dcg += DCG_WEIGHTS.get(pos, 0.0)
            if r["sponsored"]:
                b_spon += 1
                spon_slots += 1
            else:
                b_org += 1
                org_slots += 1

        total_weight += weight
        org_weighted += weight * (b_org / top8_slots)
        spon_weighted += weight * (b_spon / top8_slots)
        dcg_weighted += weight * b_dcg

    if total_weight == 0:
        return {
            "measured_slices": 0,
            "organic_sov_pct": 0.0,
            "sponsored_sov_pct": 0.0,
            "total_sov_pct": 0.0,
            "top8_dcg": 0.0,
            "avg_top8_rank": None,
            "in_stock_pct": None,
            "brand_top8_slots": 0,
            "organic_slots": 0,
            "sponsored_slots": 0,
            "oos_slots": 0,
        }

    org_pct = round(100.0 * org_weighted / total_weight, 2)
    spon_pct = round(100.0 * spon_weighted / total_weight, 2)
    return {
        "measured_slices": len(slice_keys),
        "organic_sov_pct": org_pct,
        "sponsored_sov_pct": spon_pct,
        "total_sov_pct": round(org_pct + spon_pct, 2),
        "top8_dcg": round(dcg_weighted / total_weight, 4),
        "avg_top8_rank": round(rank_sum / brand_slots, 2) if brand_slots else None,
        "in_stock_pct": round(100.0 * brand_in_stock_slots / brand_slots, 2) if brand_slots else None,
        "brand_top8_slots": brand_slots,
        "organic_slots": org_slots,
        "sponsored_slots": spon_slots,
        "oos_slots": brand_oos_slots,
    }


def _get_oos_alerts(
    conn: sqlite3.Connection,
    *,
    excluded_store_ids: list[str],
    latest_day: str,
    city: str | None = None,
    target_brand: str = "Peakfuel",
) -> dict[str, Any]:
    """Compute stock-first summary & prioritized OOS SKU alerts across measured SERPs."""
    excluded_set = set(excluded_store_ids)
    where_sql = "s.brand = ? AND s.is_store_mismatch = 0"
    params: list[Any] = [target_brand]
    if city:
        where_sql += " AND st.city = ?"
        params.append(city)
    rows = conn.execute(
        f"""
        SELECT s.store_id, st.name AS store_name, st.city, s.keyword, kw.monthly_searches,
               s.day, s.position, s.product_id, s.title, s.in_stock
        FROM serp_results s
        JOIN stores st ON st.store_id = s.store_id
        JOIN keywords kw ON kw.keyword = s.keyword
        WHERE {where_sql}
        """,
        params,
    ).fetchall()

    total_appearances = 0
    in_stock_appearances = 0
    top8_appearances = 0
    top8_in_stock = 0

    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for r in rows:
        if r["store_id"] in excluded_set:
            continue
        total_appearances += 1
        in_stk = bool(r["in_stock"])
        if in_stk:
            in_stock_appearances += 1
        if r["position"] <= 8:
            top8_appearances += 1
            if in_stk:
                top8_in_stock += 1

        gkey = (r["store_id"], r["product_id"], r["keyword"])
        item = grouped.setdefault(
            gkey,
            {
                "store_id": r["store_id"],
                "store_name": r["store_name"],
                "city": r["city"],
                "product_id": r["product_id"],
                "title": r["title"],
                "keyword": r["keyword"],
                "monthly_searches": int(r["monthly_searches"]),
                "total_days": 0,
                "oos_days": 0,
                "top8_oos_days": 0,
                "oos_dates": [],
                "latest_day_in_stock": None,
                "best_position": 99,
            },
        )
        item["total_days"] += 1
        item["best_position"] = min(item["best_position"], int(r["position"]))
        if not in_stk:
            item["oos_days"] += 1
            item["oos_dates"].append(r["day"])
            if r["position"] <= 8:
                item["top8_oos_days"] += 1
        if r["day"] == latest_day:
            item["latest_day_in_stock"] = in_stk

    alerts: list[dict[str, Any]] = []
    for item in grouped.values():
        if item["oos_days"] == 0:
            continue
        oos_dates = sorted(item["oos_dates"])
        # Flag persistent/active OOS first (active on latest day or >= 3 days OOS)
        is_chronic = item["oos_days"] >= 4 or item["latest_day_in_stock"] is False
        if not is_chronic:
            continue
        alerts.append(
            {
                "store_id": item["store_id"],
                "store_name": item["store_name"],
                "city": item["city"],
                "product_id": item["product_id"],
                "title": item["title"],
                "keyword": item["keyword"],
                "monthly_searches": item["monthly_searches"],
                "oos_days": item["oos_days"],
                "total_days": item["total_days"],
                "top8_oos_days": item["top8_oos_days"],
                "first_oos_day": oos_dates[0],
                "latest_oos_day": oos_dates[-1],
                "active_on_latest_day": item["latest_day_in_stock"] is False,
                "best_position": item["best_position"],
                "severity": "critical" if (item["oos_days"] >= 6 and item["monthly_searches"] >= 50000) else "high",
            }
        )

    alerts.sort(
        key=lambda a: (
            not a["active_on_latest_day"],
            -a["oos_days"],
            -a["monthly_searches"],
            a["store_id"],
        )
    )

    return {
        "overall_in_stock_pct": round(100.0 * in_stock_appearances / total_appearances, 2) if total_appearances else None,
        "top8_in_stock_pct": round(100.0 * top8_in_stock / top8_appearances, 2) if top8_appearances else None,
        "total_oos_appearances": total_appearances - in_stock_appearances,
        "chronic_oos_alerts_count": len(alerts),
        "alerts": alerts[:15],
    }


def _compute_competitor_attribution(
    slices: dict[tuple[str, str, str], dict[str, Any]],
    rows_by_slice: dict[tuple[str, str, str], list[sqlite3.Row]],
    oos_alerts: list[dict[str, Any]],
    *,
    days: list[str],
    target_brand: str = "Peakfuel",
) -> list[dict[str, Any]]:
    """Identify which competitors gained Peakfuel's slots, where, and since when."""
    if len(days) < 4:
        return []

    mid = len(days) // 2
    baseline_days = set(days[:mid])
    recent_days = set(days[mid:])

    oos_pairs = {(a["store_id"], a["keyword"]) for a in oos_alerts}
    brands = sorted({r["brand"] for rows in rows_by_slice.values() for r in rows if r["brand"] != target_brand})

    by_city_kw: dict[tuple[str, str], list[tuple[str, str, str]]] = defaultdict(list)
    for k, meta in slices.items():
        by_city_kw[(meta["city"], meta["keyword"])].append(k)

    findings: list[dict[str, Any]] = []
    for (city, kw), keys in by_city_kw.items():
        base_keys = [k for k in keys if k[2] in baseline_days]
        rec_keys = [k for k in keys if k[2] in recent_days]
        if not base_keys or not rec_keys:
            continue

        pf_base = _compute_brand_kpis(base_keys, slices, rows_by_slice, brand=target_brand)
        pf_rec = _compute_brand_kpis(rec_keys, slices, rows_by_slice, brand=target_brand)
        pf_delta_pp = round(pf_rec["total_sov_pct"] - pf_base["total_sov_pct"], 2)
        pf_org_delta_pp = round(pf_rec["organic_sov_pct"] - pf_base["organic_sov_pct"], 2)

        if pf_delta_pp >= -2.0:
            continue

        # Check which competitor(s) gained the most Top-8 SOV on this city x keyword
        keys_by_day: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        for k in keys:
            keys_by_day[k[2]].append(k)

        for comp in brands:
            c_base = _compute_brand_kpis(base_keys, slices, rows_by_slice, brand=comp)
            c_rec = _compute_brand_kpis(rec_keys, slices, rows_by_slice, brand=comp)
            comp_org_delta = round(c_rec["organic_sov_pct"] - c_base["organic_sov_pct"], 2)
            comp_spon_delta = round(c_rec["sponsored_sov_pct"] - c_base["sponsored_sov_pct"], 2)
            comp_total_delta = round(comp_org_delta + comp_spon_delta, 2)
            if comp_total_delta <= 3.0:
                continue

            # Detect exact start day where competitor Top-8 slots exceeded baseline average
            daily_slots: list[tuple[str, int, int]] = []
            for d in days:
                d_keys = keys_by_day.get(d, [])
                kpis = _compute_brand_kpis(d_keys, slices, rows_by_slice, brand=comp)
                daily_slots.append((d, kpis["organic_slots"], kpis["sponsored_slots"]))

            base_avg = sum(o + s for d, o, s in daily_slots if d in baseline_days) / max(1, len(baseline_days))
            started_from = recent_days and min(recent_days) or days[mid]
            for d, o, s in daily_slots:
                if d >= days[max(1, mid - 2)] and (o + s) >= base_avg + max(2.0, 0.35 * base_avg):
                    started_from = d
                    break

            affected_stores = sorted(
                {
                    slices[k]["store_id"]
                    for k in rec_keys
                    if any(r["brand"] == comp for r in rows_by_slice.get(k, []))
                }
            )
            has_stock_issue = any((sid, kw) in oos_pairs for sid in affected_stores)
            if has_stock_issue and comp_spon_delta >= 5.0:
                cause = "stock_oos_and_competitor_ad_push"
            elif has_stock_issue:
                cause = "stock_oos_present"
            elif comp_spon_delta >= 5.0:
                cause = "competitor_sponsored_and_organic_push"
            else:
                cause = "organic_rank_displacement"

            findings.append(
                {
                    "competitor": comp,
                    "city": city,
                    "keyword": kw,
                    "monthly_searches": slices[keys[0]]["monthly_searches"],
                    "stores": affected_stores,
                    "started_from_day": started_from,
                    "peakfuel_total_sov_delta_pp": pf_delta_pp,
                    "peakfuel_organic_sov_delta_pp": pf_org_delta_pp,
                    "competitor_total_sov_delta_pp": comp_total_delta,
                    "competitor_organic_sov_delta_pp": comp_org_delta,
                    "competitor_sponsored_sov_delta_pp": comp_spon_delta,
                    "stock_first_note": (
                        "Peakfuel had chronic OOS on this keyword/city—check stock alerts first."
                        if has_stock_issue
                        else "Peakfuel in-stock was healthy here; loss is competitive displacement."
                    ),
                    "attributed_cause": cause,
                }
            )

    findings.sort(key=lambda x: (-x["monthly_searches"], -x["competitor_total_sov_delta_pp"]))
    return findings


def get_trends(conn: sqlite3.Connection, *, city: str | None = None) -> dict[str, Any]:
    ver_key = get_db_version_key(conn)
    cache_key = (ver_key, city) if ver_key is not None else None
    if cache_key is not None:
        with _ANALYTICS_LOCK:
            cached = _TRENDS_CACHE.get(cache_key)
            if cached is not None:
                return cached

    trust = run_trust_checks(conn)
    excluded = trust["excluded_store_ids"]
    slices, rows_by_slice = _load_measured_top8_context(conn, excluded_store_ids=excluded, city=city)
    days = trust["dimensions"]["day_range"]
    by_day: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for k in slices:
        by_day[k[2]].append(k)
    all_days = sorted(by_day)

    daily: list[dict[str, Any]] = []
    for d in all_days:
        d_keys = by_day[d]
        kpis = _compute_brand_kpis(d_keys, slices, rows_by_slice, brand="Peakfuel")
        partial_on_day = sum(1 for k in d_keys if slices[k]["status"] == "partial")
        daily.append(
            {
                "day": d,
                **kpis,
                "partial_pages_2_3_slices": partial_on_day,
            }
        )

    res = {
        "city": city,
        "day_range": days,
        "excluded_store_ids": excluded,
        "daily": daily,
    }
    if cache_key is not None:
        with _ANALYTICS_LOCK:
            _cache_put(_TRENDS_CACHE, cache_key, res)
    return res


def get_morning_summary(conn: sqlite3.Connection, *, city: str | None = None) -> dict[str, Any]:
    ver_key = get_db_version_key(conn)
    cache_key = (ver_key, city) if ver_key is not None else None
    if cache_key is not None:
        with _ANALYTICS_LOCK:
            cached = _SUMMARY_CACHE.get(cache_key)
            if cached is not None:
                return cached

    trust = run_trust_checks(conn)
    excluded = trust["excluded_store_ids"]
    slices, rows_by_slice = _load_measured_top8_context(conn, excluded_store_ids=excluded, city=city)
    all_days = sorted({k[2] for k in slices})
    if not all_days:
        return {"error": "No measured slices in database", "trust": trust}

    latest_day = all_days[-1]
    prev_day = all_days[-2] if len(all_days) >= 2 else latest_day
    baseline_days = set(all_days[: max(1, len(all_days) // 2)])

    latest_keys = [k for k in slices if k[2] == latest_day]
    prev_keys = [k for k in slices if k[2] == prev_day]
    base_keys = [k for k in slices if k[2] in baseline_days]

    latest_kpis = _compute_brand_kpis(latest_keys, slices, rows_by_slice)
    prev_kpis = _compute_brand_kpis(prev_keys, slices, rows_by_slice)
    base_kpis = _compute_brand_kpis(base_keys, slices, rows_by_slice)

    stock_first = _get_oos_alerts(conn, excluded_store_ids=excluded, latest_day=latest_day, city=city)
    competitors = _compute_competitor_attribution(
        slices, rows_by_slice, stock_first["alerts"], days=all_days
    )

    org_vs_base = round(latest_kpis["organic_sov_pct"] - base_kpis["organic_sov_pct"], 2)
    spon_vs_base = round(latest_kpis["sponsored_sov_pct"] - base_kpis["sponsored_sov_pct"], 2)
    dcg_vs_base = round(latest_kpis["top8_dcg"] - base_kpis["top8_dcg"], 4)

    top_alert = stock_first["alerts"][0] if stock_first["alerts"] else None
    top_comp = competitors[0] if competitors else None

    scope_label = city if city else "All Cities"
    headline_parts = [
        f"On {latest_day} ({scope_label}), Peakfuel Top-8 Organic SOV is {latest_kpis['organic_sov_pct']}% "
        f"({org_vs_base:+.2f} pp vs Week 1) and Sponsored SOV is {latest_kpis['sponsored_sov_pct']}% ({spon_vs_base:+.2f} pp)."
    ]
    if top_alert:
        headline_parts.append(
            f"Stock First: {top_alert['title']} is OOS in {top_alert['store_name']} ({top_alert['city']}) "
            f"for {top_alert['oos_days']} days on '{top_alert['keyword']}'."
        )
    if top_comp:
        headline_parts.append(
            f"Competition: {top_comp['competitor']} gained {top_comp['competitor_total_sov_delta_pp']:+.1f} pp Top-8 SOV "
            f"in {top_comp['city']} on '{top_comp['keyword']}' since {top_comp['started_from_day']}."
        )

    active_stores_count = len({k[0] for k in slices})
    res = {
        "brand": "Peakfuel",
        "city": city,
        "active_stores_count": active_stores_count,
        "latest_day": latest_day,
        "previous_day": prev_day,
        "baseline_window": [min(baseline_days), max(baseline_days)],
        "executive_headline": " ".join(headline_parts),
        "kpis": {
            "latest": latest_kpis,
            "previous_day": prev_kpis,
            "baseline_week1": base_kpis,
            "deltas_vs_prev_day": {
                "organic_sov_pp": round(latest_kpis["organic_sov_pct"] - prev_kpis["organic_sov_pct"], 2),
                "sponsored_sov_pp": round(latest_kpis["sponsored_sov_pct"] - prev_kpis["sponsored_sov_pct"], 2),
                "top8_dcg": round(latest_kpis["top8_dcg"] - prev_kpis["top8_dcg"], 4),
            },
            "deltas_vs_baseline": {
                "organic_sov_pp": org_vs_base,
                "sponsored_sov_pp": spon_vs_base,
                "top8_dcg": dcg_vs_base,
            },
        },
        "stock_first": stock_first,
        "competitor_attribution": competitors,
        "trust": {
            "trust_status": trust["trust_status"],
            "summary_headline": trust["summary_headline"],
            "top8_coverage_pct": trust["coverage"]["top8_coverage_pct"],
            "full_serp_coverage_pct": trust["coverage"]["full_serp_coverage_pct"],
            "excluded_store_ids": trust["excluded_store_ids"],
            "partial_page2_3_slices": trust["coverage"]["partial_page1_valid_slices"],
        },
    }
    if cache_key is not None:
        with _ANALYTICS_LOCK:
            _cache_put(_SUMMARY_CACHE, cache_key, res)
    return res


def get_keyword_breakdown(conn: sqlite3.Connection, *, city: str | None = None) -> dict[str, Any]:
    ver_key = get_db_version_key(conn)
    cache_key = (ver_key, city) if ver_key is not None else None
    if cache_key is not None:
        with _ANALYTICS_LOCK:
            cached = _KEYWORDS_CACHE.get(cache_key)
            if cached is not None:
                return cached

    trust = run_trust_checks(conn)
    excluded = trust["excluded_store_ids"]
    slices, rows_by_slice = _load_measured_top8_context(conn, excluded_store_ids=excluded, city=city)
    all_days = sorted({k[2] for k in slices})
    mid = len(all_days) // 2
    base_days = set(all_days[:mid])
    rec_days = set(all_days[mid:])

    by_kw: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for k in slices:
        by_kw[k[1]].append(k)

    keywords = conn.execute("SELECT keyword, monthly_searches FROM keywords ORDER BY monthly_searches DESC").fetchall()
    out: list[dict[str, Any]] = []
    for kw_row in keywords:
        kw = kw_row["keyword"]
        kw_keys = by_kw.get(kw, [])
        base_keys = [k for k in kw_keys if k[2] in base_days]
        rec_keys = [k for k in kw_keys if k[2] in rec_days]

        overall = _compute_brand_kpis(kw_keys, slices, rows_by_slice)
        base_kpis = _compute_brand_kpis(base_keys, slices, rows_by_slice)
        rec_kpis = _compute_brand_kpis(rec_keys, slices, rows_by_slice)

        # Top competitor in recent window
        comp_slots: dict[str, int] = defaultdict(int)
        for k in rec_keys:
            for r in rows_by_slice.get(k, []):
                if r["brand"] != "Peakfuel":
                    comp_slots[r["brand"]] += 1
        top_comp = max(comp_slots.items(), key=lambda x: x[1])[0] if comp_slots else None

        out.append(
            {
                "keyword": kw,
                "monthly_searches": int(kw_row["monthly_searches"]),
                "overall": overall,
                "recent": rec_kpis,
                "baseline": base_kpis,
                "organic_sov_delta_pp": round(rec_kpis["organic_sov_pct"] - base_kpis["organic_sov_pct"], 2),
                "sponsored_sov_delta_pp": round(rec_kpis["sponsored_sov_pct"] - base_kpis["sponsored_sov_pct"], 2),
                "dcg_delta": round(rec_kpis["top8_dcg"] - base_kpis["top8_dcg"], 4),
                "top_competitor": top_comp,
            }
        )

    res = {
        "city": city,
        "excluded_store_ids": excluded,
        "keywords": out,
    }
    if cache_key is not None:
        with _ANALYTICS_LOCK:
            _cache_put(_KEYWORDS_CACHE, cache_key, res)
    return res


def get_store_and_city_breakdown(conn: sqlite3.Connection) -> dict[str, Any]:
    ver_key = get_db_version_key(conn)
    if ver_key is not None:
        with _ANALYTICS_LOCK:
            cached = _STORES_CACHE.get(ver_key)
            if cached is not None:
                return cached

    trust = run_trust_checks(conn)
    excluded = set(trust["excluded_store_ids"])
    # Load all slices including S07 so store view can show S07 transparently marked as alias
    slices_all, rows_all = _load_measured_top8_context(conn, excluded_store_ids=[])
    all_days = sorted({k[2] for k in slices_all})
    mid = len(all_days) // 2
    base_days = set(all_days[:mid])
    rec_days = set(all_days[mid:])

    stores = conn.execute("SELECT * FROM stores ORDER BY store_id").fetchall()
    store_items: list[dict[str, Any]] = []
    for st in stores:
        sid = st["store_id"]
        s_keys = [k for k in slices_all if k[0] == sid]
        base_k = [k for k in s_keys if k[2] in base_days]
        rec_k = [k for k in s_keys if k[2] in rec_days]
        overall = _compute_brand_kpis(s_keys, slices_all, rows_all)
        rec = _compute_brand_kpis(rec_k, slices_all, rows_all)
        base = _compute_brand_kpis(base_k, slices_all, rows_all)

        partial_cnt = int(
            conn.execute(
                "SELECT COUNT(*) FROM crawl_slices WHERE store_id = ? AND status = 'partial'", (sid,)
            ).fetchone()[0]
        )
        store_items.append(
            {
                "store_id": sid,
                "name": st["name"],
                "city": st["city"],
                "lat": st["lat"],
                "lng": st["lng"],
                "is_duplicate_alias": sid in excluded,
                "excluded_from_aggregations": sid in excluded,
                "partial_pages_2_3_slices": partial_cnt,
                "overall": overall,
                "recent": rec,
                "organic_sov_delta_pp": round(rec["organic_sov_pct"] - base["organic_sov_pct"], 2),
                "dcg_delta": round(rec["top8_dcg"] - base["top8_dcg"], 4),
            }
        )

    # Cities computed strictly on deduplicated stores
    slices_dedup = {k: v for k, v in slices_all.items() if k[0] not in excluded}
    cities = sorted({st["city"] for st in stores})
    city_items: list[dict[str, Any]] = []
    for c_name in cities:
        c_keys = [k for k, m in slices_dedup.items() if m["city"] == c_name]
        base_k = [k for k in c_keys if k[2] in base_days]
        rec_k = [k for k in c_keys if k[2] in rec_days]
        overall = _compute_brand_kpis(c_keys, slices_dedup, rows_all)
        rec = _compute_brand_kpis(rec_k, slices_dedup, rows_all)
        base = _compute_brand_kpis(base_k, slices_dedup, rows_all)
        city_items.append(
            {
                "city": c_name,
                "active_stores_count": len({k[0] for k in c_keys}),
                "overall": overall,
                "recent": rec,
                "baseline": base,
                "organic_sov_delta_pp": round(rec["organic_sov_pct"] - base["organic_sov_pct"], 2),
                "sponsored_sov_delta_pp": round(rec["sponsored_sov_pct"] - base["sponsored_sov_pct"], 2),
                "dcg_delta": round(rec["top8_dcg"] - base["top8_dcg"], 4),
            }
        )

    res = {
        "excluded_store_ids": sorted(excluded),
        "duplicate_aliases": trust["duplicate_aliases"],
        "cities": city_items,
        "stores": store_items,
    }
    if ver_key is not None:
        with _ANALYTICS_LOCK:
            _cache_put(_STORES_CACHE, ver_key, res, max_entries=8)
    return res


def warm_analytics_cache(conn: sqlite3.Connection) -> None:
    """Pre-compute trust, store/city, and all city-scoped analytics caches at startup."""
    run_trust_checks(conn)
    get_store_and_city_breakdown(conn)
    for city_scope in (None, "Bengaluru", "Pune"):
        get_morning_summary(conn, city=city_scope)
        get_trends(conn, city=city_scope)
        get_keyword_breakdown(conn, city=city_scope)


def get_drilldown(
    conn: sqlite3.Connection,
    *,
    keyword: str | None = None,
    store_id: str | None = None,
    city: str | None = None,
    day: str | None = None,
    include_alias: bool = False,
) -> dict[str, Any]:
    trust = run_trust_checks(conn)
    alias_set = set(trust["excluded_store_ids"])
    excluded = [] if (include_alias or store_id) else trust["excluded_store_ids"]

    where = ["1=1"]
    params: list[Any] = []
    if excluded:
        placeholders = ",".join("?" for _ in excluded)
        where.append(f"cs.store_id NOT IN ({placeholders})")
        params.extend(excluded)
    if keyword:
        where.append("cs.keyword = ?")
        params.append(keyword)
    if store_id:
        where.append("cs.store_id = ?")
        params.append(store_id)
    if city:
        where.append("st.city = ?")
        params.append(city)
    if day:
        where.append("cs.day = ?")
        params.append(day)

    slice_rows = conn.execute(
        f"""
        SELECT cs.store_id, st.name AS store_name, st.city, cs.keyword, cs.day,
               cs.status, cs.expected_total, cs.pages_fetched, cs.max_page_expected,
               cs.last_error, p1.status AS p1_status
        FROM crawl_slices cs
        JOIN stores st ON st.store_id = cs.store_id
        LEFT JOIN crawl_pages p1 ON p1.store_id = cs.store_id AND p1.keyword = cs.keyword AND p1.day = cs.day AND p1.page = 1
        WHERE {' AND '.join(where)}
        ORDER BY cs.day DESC, cs.store_id ASC, cs.keyword ASC
        LIMIT 200
        """,
        params,
    ).fetchall()

    serp_rows = conn.execute(
        f"""
        SELECT s.store_id, st.name AS store_name, st.city, s.keyword, s.day,
               s.page, s.position, s.product_id, s.title, s.brand,
               s.price, s.mrp, s.in_stock, s.sponsored
        FROM serp_results s
        JOIN crawl_slices cs ON cs.store_id = s.store_id AND cs.keyword = s.keyword AND cs.day = s.day
        JOIN stores st ON st.store_id = s.store_id
        WHERE {' AND '.join(where)}
        ORDER BY s.day DESC, s.store_id ASC, s.keyword ASC, s.position ASC
        LIMIT 300
        """,
        params,
    ).fetchall()

    return {
        "filters": {
            "keyword": keyword,
            "store_id": store_id,
            "city": city,
            "day": day,
            "include_alias": include_alias,
        },
        "excluded_store_ids": excluded,
        "slices": [
            {
                **dict(r),
                "is_duplicate_alias": r["store_id"] in alias_set,
                "top8_valid": r["p1_status"] == "ok",
                "full_serp_valid": r["status"] == "complete",
            }
            for r in slice_rows
        ],
        "results": [
            {
                **dict(r),
                "in_stock": bool(r["in_stock"]),
                "sponsored": bool(r["sponsored"]),
            }
            for r in serp_rows
        ],
    }
