"""Unit and integration tests for checks.py, analytics.py, and FastAPI endpoints."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analytics import (  # noqa: E402
    _compute_brand_kpis,
    _load_measured_top8_context,
    get_morning_summary,
)
from app.checks import run_trust_checks  # noqa: E402
from app.db import (  # noqa: E402
    connect_db,
    finalize_slice,
    init_db,
    save_page_result,
    upsert_dimensions,
)
from app.main import app  # noqa: E402

REAL_DB = BACKEND_DIR / "data" / "quickshelf.db"


def _seed_synthetic_db(db_path: Path) -> None:
    init_db(db_path)
    conn = connect_db(db_path)
    stores = [
        {"store_id": "S01", "name": "Kora", "city": "Bengaluru", "lat": 12.9, "lng": 77.6},
        {"store_id": "S02", "name": "Indi", "city": "Bengaluru", "lat": 12.97, "lng": 77.64},
    ]
    keywords = [
        {"keyword": "protein bar", "monthly_searches": 90000},
        {"keyword": "oats", "monthly_searches": 60000},
        {"keyword": "matcha powder", "monthly_searches": 2000},
    ]
    upsert_dimensions(conn, stores, keywords, ["2026-11-01"])

    # S01 protein bar: 4 slots, pos 1 Peakfuel organic, pos 2 Peakfuel sponsored, pos 3-4 Brawn
    save_page_result(
        conn,
        requested_store_id="S01",
        keyword="protein bar",
        day="2026-11-01",
        page=1,
        status="ok",
        http_status=200,
        attempts=1,
        payload={
            "store_id": "S01",
            "total": 4,
            "has_next": False,
            "results": [
                {"position": 1, "product_id": "P1", "title": "PF1", "brand": "Peakfuel", "price": 50, "mrp": 60, "in_stock": True, "sponsored": False},
                {"position": 2, "product_id": "P2", "title": "PF2", "brand": "Peakfuel", "price": 55, "mrp": 60, "in_stock": True, "sponsored": True},
                {"position": 3, "product_id": "P3", "title": "B1", "brand": "Brawn", "price": 50, "mrp": 60, "in_stock": True, "sponsored": False},
                {"position": 4, "product_id": "P4", "title": "B2", "brand": "Brawn", "price": 50, "mrp": 60, "in_stock": True, "sponsored": False},
            ],
        },
    )
    finalize_slice(
        conn, store_id="S01", keyword="protein bar", day="2026-11-01", status="complete",
        expected_total=4, pages_fetched=1, max_page_expected=1, response_store_id="S01",
        store_mismatch=False, attempts=1, last_error=None,
    )

    # S01 oats: Page 1 failed (unmeasured) -> MUST be excluded from SOV denominator!
    save_page_result(
        conn,
        requested_store_id="S01",
        keyword="oats",
        day="2026-11-01",
        page=1,
        status="http_error",
        http_status=502,
        attempts=3,
        payload=None,
        error_detail="http_502",
    )
    finalize_slice(
        conn, store_id="S01", keyword="oats", day="2026-11-01", status="failed",
        expected_total=None, pages_fetched=0, max_page_expected=None, response_store_id=None,
        store_mismatch=False, attempts=3, last_error="http_502",
    )

    # S01 matcha powder: legitimate total == 0
    save_page_result(
        conn,
        requested_store_id="S01",
        keyword="matcha powder",
        day="2026-11-01",
        page=1,
        status="ok",
        http_status=200,
        attempts=1,
        payload={"store_id": "S01", "total": 0, "has_next": False, "results": []},
    )
    finalize_slice(
        conn, store_id="S01", keyword="matcha powder", day="2026-11-01", status="complete",
        expected_total=0, pages_fetched=1, max_page_expected=1, response_store_id="S01",
        store_mismatch=False, attempts=1, last_error=None,
    )

    # S02 protein bar: store_mismatch -> flagged and excluded from denominators
    save_page_result(
        conn,
        requested_store_id="S02",
        keyword="protein bar",
        day="2026-11-01",
        page=1,
        status="mismatch",
        http_status=200,
        attempts=1,
        payload={
            "store_id": "S01",
            "total": 2,
            "has_next": False,
            "results": [
                {"position": 1, "product_id": "P3", "title": "B1", "brand": "Brawn", "price": 50, "mrp": 60, "in_stock": True, "sponsored": False},
                {"position": 2, "product_id": "P4", "title": "B2", "brand": "Brawn", "price": 50, "mrp": 60, "in_stock": True, "sponsored": False},
            ],
        },
        error_detail="store_mismatch:S01",
    )
    finalize_slice(
        conn, store_id="S02", keyword="protein bar", day="2026-11-01", status="mismatch",
        expected_total=2, pages_fetched=1, max_page_expected=1, response_store_id="S01",
        store_mismatch=True, attempts=1, last_error="store_mismatch:S01",
    )

    # S02 oats: Peakfuel at position 8 (valid) -> checks DCG rank sensitivity
    save_page_result(
        conn,
        requested_store_id="S02",
        keyword="oats",
        day="2026-11-01",
        page=1,
        status="ok",
        http_status=200,
        attempts=1,
        payload={
            "store_id": "S02",
            "total": 8,
            "has_next": False,
            "results": [
                {
                    "position": pos,
                    "product_id": f"X{pos}",
                    "title": f"Item {pos}",
                    "brand": "Peakfuel" if pos == 8 else "Brawn",
                    "price": 50,
                    "mrp": 60,
                    "in_stock": True,
                    "sponsored": False,
                }
                for pos in range(1, 9)
            ],
        },
    )
    finalize_slice(
        conn, store_id="S02", keyword="oats", day="2026-11-01", status="complete",
        expected_total=8, pages_fetched=1, max_page_expected=1, response_store_id="S02",
        store_mismatch=False, attempts=1, last_error=None,
    )

    # S02 matcha powder: legitimate total == 0
    save_page_result(
        conn,
        requested_store_id="S02",
        keyword="matcha powder",
        day="2026-11-01",
        page=1,
        status="ok",
        http_status=200,
        attempts=1,
        payload={"store_id": "S02", "total": 0, "has_next": False, "results": []},
    )
    finalize_slice(
        conn, store_id="S02", keyword="matcha powder", day="2026-11-01", status="complete",
        expected_total=0, pages_fetched=1, max_page_expected=1, response_store_id="S02",
        store_mismatch=False, attempts=1, last_error=None,
    )
    conn.close()


def test_checks_and_metrics_synthetic_guards(tmp_path: Path) -> None:
    db_path = tmp_path / "synth.db"
    _seed_synthetic_db(db_path)

    conn = connect_db(db_path, read_only=True)
    trust = run_trust_checks(conn)
    assert trust["trust_status"] == "degraded"
    assert trust["coverage"]["failed_slices"] == 1
    assert trust["coverage"]["store_mismatch_slices"] == 1
    assert trust["coverage"]["legitimate_empty_slices"] == 2
    assert trust["coverage"]["top8_unmeasured_slices"] == 2

    slices, rows_by_slice = _load_measured_top8_context(conn, excluded_store_ids=[])
    # Only S01/protein bar and S02/oats are measured non-empty Top-8 slices
    assert set(slices.keys()) == {("S01", "protein bar", "2026-11-01"), ("S02", "oats", "2026-11-01")}

    # Verify S01 protein bar: 1/4 organic (25%), 1/4 sponsored (25%)
    s1_kpis = _compute_brand_kpis([("S01", "protein bar", "2026-11-01")], slices, rows_by_slice)
    assert s1_kpis["organic_sov_pct"] == 25.0
    assert s1_kpis["sponsored_sov_pct"] == 25.0
    expected_dcg_s1 = (1.0 / math.log2(2)) + (1.0 / math.log2(3))
    assert math.isclose(s1_kpis["top8_dcg"], round(expected_dcg_s1, 4), rel_tol=1e-4)

    # Verify S02 oats: Peakfuel at pos 8 -> 1/8 organic (12.5%), 0% sponsored, lower DCG
    s2_kpis = _compute_brand_kpis([("S02", "oats", "2026-11-01")], slices, rows_by_slice)
    assert s2_kpis["organic_sov_pct"] == 12.5
    assert s2_kpis["sponsored_sov_pct"] == 0.0
    assert s2_kpis["top8_dcg"] < s1_kpis["top8_dcg"]

    # Verify weighted aggregation excludes failed/mismatched slices from denominator
    combined = _compute_brand_kpis(list(slices.keys()), slices, rows_by_slice)
    expected_org = 100.0 * (90000 * 0.25 + 60000 * 0.125) / (90000 + 60000)
    expected_spon = 100.0 * (90000 * 0.25 + 60000 * 0.0) / (90000 + 60000)
    assert math.isclose(combined["organic_sov_pct"], round(expected_org, 2), abs_tol=0.01)
    assert math.isclose(combined["sponsored_sov_pct"], round(expected_spon, 2), abs_tol=0.01)
    conn.close()


@pytest.mark.skipif(not REAL_DB.exists(), reason="Real crawled quickshelf.db not present")
def test_real_db_trust_and_analytics() -> None:
    conn = connect_db(REAL_DB, read_only=True)
    trust = run_trust_checks(conn)

    assert trust["trust_status"] == "trusted_with_caveats"
    assert trust["excluded_store_ids"] == ["S07"]
    assert trust["duplicate_aliases"][0]["canonical_store_id"] == "S03"
    assert trust["duplicate_aliases"][0]["alias_store_id"] == "S07"
    assert trust["coverage"]["top8_coverage_pct"] == 100.0
    assert trust["coverage"]["full_serp_coverage_pct"] == 97.02
    assert trust["coverage"]["partial_page1_valid_slices"] == 55
    assert trust["coverage"]["legitimate_empty_slices"] == 70
    assert trust["partial_page2_3_failures"][0]["day"] == "2026-11-09"
    assert trust["partial_page2_3_failures"][0]["stores"] == ["S01", "S02", "S04", "S05", "S06"]
    assert trust["partial_page2_3_failures"][0]["top8_page1_valid"] is True
    assert trust["partial_page2_3_failures"][0]["pages_2_3_valid"] is False

    summary = get_morning_summary(conn)
    assert summary["latest_day"] == "2026-11-14"
    assert summary["kpis"]["latest"]["organic_sov_pct"] > 0
    assert summary["kpis"]["latest"]["sponsored_sov_pct"] > 0
    assert summary["stock_first"]["alerts"][0]["store_id"] in {"S04", "S05"}
    assert summary["stock_first"]["alerts"][0]["keyword"] == "protein bar"
    assert summary["competitor_attribution"][0]["competitor"] == "Brawn"
    assert summary["competitor_attribution"][0]["city"] == "Bengaluru"
    assert summary["competitor_attribution"][0]["keyword"] == "protein bar"
    conn.close()


@pytest.mark.skipif(not REAL_DB.exists(), reason="Real crawled quickshelf.db not present")
def test_fastapi_endpoints_integration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PART2_DB_PATH", str(REAL_DB))
    client = TestClient(app)

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["ok"] is True
    assert r_health.json()["journal_mode"] == "wal"

    r_trust = client.get("/api/trust")
    assert r_trust.status_code == 200
    assert r_trust.json()["coverage"]["top8_coverage_pct"] == 100.0

    r_summary = client.get("/api/morning-summary")
    assert r_summary.status_code == 200
    assert r_summary.json()["trust"]["excluded_store_ids"] == ["S07"]

    r_trends = client.get("/api/trends")
    assert r_trends.status_code == 200
    daily = r_trends.json()["daily"]
    assert len(daily) == 14
    nov9 = next(d for d in daily if d["day"] == "2026-11-09")
    assert nov9["partial_pages_2_3_slices"] == 55

    r_kws = client.get("/api/keywords")
    assert r_kws.status_code == 200
    assert len(r_kws.json()["keywords"]) == 12

    r_stores = client.get("/api/stores")
    assert r_stores.status_code == 200
    s07 = next(s for s in r_stores.json()["stores"] if s["store_id"] == "S07")
    assert s07["is_duplicate_alias"] is True
    assert s07["excluded_from_aggregations"] is True

    r_cities = client.get("/api/cities")
    assert r_cities.status_code == 200
    blr = next(c for c in r_cities.json()["cities"] if c["city"] == "Bengaluru")
    assert blr["active_stores_count"] == 6  # S01..S06 (S07 excluded)

    r_drill = client.get("/api/drilldown", params={"keyword": "protein bar", "city": "Bengaluru", "day": "2026-11-09"})
    assert r_drill.status_code == 200
    slices = r_drill.json()["slices"]
    assert len(slices) == 6
    s01_slice = next(s for s in slices if s["store_id"] == "S01")
    assert s01_slice["top8_valid"] is True
    assert s01_slice["full_serp_valid"] is False

    r_dash = client.get(
        "/api/dashboard",
        params={"city": "Pune"},
        headers={"Origin": "https://frontend-wheat-xi-97.vercel.app"},
    )
    assert r_dash.status_code == 200
    assert r_dash.headers.get("access-control-allow-origin") == "https://frontend-wheat-xi-97.vercel.app"
    dash = r_dash.json()
    assert set(dash.keys()) == {"trust", "summary", "trends", "keywords", "stores"}
    assert dash["summary"]["city"] == "Pune"
