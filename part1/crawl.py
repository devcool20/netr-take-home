"""CLI entrypoint for Part 1: Zepto endpoint discovery, live crawling, parsing, and verification."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from .client import RateLimitError, SessionExpiredError, WafChallengeError, ZeptoDirectClient
from .config import (
    CAPTURES_DIR,
    DISCOVERED_PATH,
    KEYWORDS,
    LOCALITIES,
    Locality,
    OUTPUT_DIR,
    RAW_DIR,
    TARGET_BRAND,
)
from .discovery import SESSION_PATH, discover_from_har, find_latest_har
from .parser import parse_raw_directory
from .verify import verify_csv

AUTOCOMPLETE_URL = "https://bff-gateway.zepto.com/api/v1/maps/place/autocomplete/"
PLACE_DETAILS_URL = "https://bff-gateway.zepto.com/api/v1/maps/place/details/"
ADDR_LOCATION_URL = "https://bff-gateway.zepto.com/api/v1/user/customer/address/location"
GET_PAGE_URL = "https://bff-gateway.zepto.com/lms/api/v2/get_page"
SEARCH_URL = "https://bff-gateway.zepto.com/search-federator-service/api/v1/search"


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _resolve_coordinates(client: ZeptoDirectClient, loc: Locality) -> tuple[float, float, str]:
    """Try Zepto autocomplete/details first; fall back to verified coords + reverse-geocode on 429."""
    try:
        ac = client.request_json(
            "GET",
            AUTOCOMPLETE_URL,
            category="geocode",
            params={"place_name": loc.name},
            save_name=f"geocode_autocomplete__{loc.slug}",
            meta={"locality": loc.name},
            max_attempts=2,
        )
        preds = ac.get("predictions") or []
        if preds:
            place_id = preds[0]["place_id"]
            details = client.request_json(
                "GET",
                PLACE_DETAILS_URL,
                category="store_resolution",
                params={"place_id": place_id},
                save_name=f"geocode_details__{loc.slug}",
                meta={"locality": loc.name, "place_id": place_id},
                max_attempts=2,
            )
            geo = (details.get("result") or {}).get("geometry", {}).get("location", {})
            if geo.get("lat") is not None and geo.get("lng") is not None:
                return float(geo["lat"]), float(geo["lng"]), "zepto_places_api"
    except RateLimitError:
        print(f"  [warn] place/autocomplete rate-limited (429) for {loc.slug}; using verified coords + address/location check.")

    rev = client.request_json(
        "GET",
        ADDR_LOCATION_URL,
        category="store_resolution",
        params={"latitude": loc.lat, "longitude": loc.lng},
        save_name=f"address_location__{loc.slug}",
        meta={"locality": loc.name, "lat": loc.lat, "lng": loc.lng},
    )
    formatted = rev.get("formattedAddress") or rev.get("shortAddress") or ""
    print(f"  [addr-check] {formatted}")
    return loc.lat, loc.lng, "zepto_address_location"


def _resolve_locality_store(client: ZeptoDirectClient, loc: Locality) -> dict[str, Any]:
    """Resolve address -> lat/lng -> dark store_id + ETAs via Zepto BFF."""
    lat, lng, coord_source = _resolve_coordinates(client, loc)

    page = client.request_json(
        "GET",
        GET_PAGE_URL,
        category="store_resolution",
        params={
            "latitude": lat,
            "longitude": lng,
            "page_type": "HOME",
            "version": "v2",
            "show_new_eta_banner": "true",
            "page_size": 3,
            "enforce_platform_type": "WEB",
        },
        save_name=f"store_resolve__{loc.slug}",
        meta={"locality": loc.name, "lat": lat, "lng": lng, "coord_source": coord_source},
    )
    ssr = page.get("storeServiceableResponse") or {}
    primary_store = ssr.get("storeId")
    secondary = ssr.get("secondaryStoreIds") or []
    if not primary_store:
        raise RuntimeError(f"Store not serviceable or storeId missing for {loc.name}")

    store_ids = [primary_store, *secondary]
    serv_data = (
        (page.get("storeServiceableInfo") or {}).get("storeServiceability", {}).get("data", {})
    )
    etas = {sid: serv_data.get(sid, {}).get("eta", -1) for sid in store_ids}
    store_name = (page.get("storeDetailsResponse") or {}).get("name", "")
    return {
        "locality": loc.name,
        "slug": loc.slug,
        "lat": lat,
        "lng": lng,
        "coord_source": coord_source,
        "store_id": primary_store,
        "store_ids": store_ids,
        "store_etas": etas,
        "store_name": store_name,
    }


def _cmd_discover(har_arg: str | None) -> int:
    har_path = Path(har_arg) if har_arg else find_latest_har(CAPTURES_DIR)
    if har_path is None or not har_path.exists():
        print(
            f"No .har capture found in {CAPTURES_DIR}.\n"
            "See part1/README.md for 60-second Chrome DevTools capture steps.",
            file=sys.stderr,
        )
        return 1

    report = discover_from_har(har_path)
    print(f"Inspected HAR: {report['source_har']}")
    print(f"Zepto API/XHR calls found: {report['total_zepto_api_calls']}")
    print(f"aws-waf-token cookie present: {report['has_aws_waf_token']}")
    print(f"Security/session header keys: {report['security_header_keys']}")
    print(f"Saved endpoint summary -> {DISCOVERED_PATH}")
    print(f"Saved local session state -> {SESSION_PATH} (gitignored)")
    return 0


def _cmd_crawl(force: bool) -> int:
    try:
        with ZeptoDirectClient(raw_dir=RAW_DIR) as client:
            for loc in LOCALITIES:
                print(f"\nResolving store for {loc.name}...")
                ctx = _resolve_locality_store(client, loc)
                print(
                    f"  -> store_id={ctx['store_id']} ({ctx['store_name']}) "
                    f"lat={ctx['lat']} lng={ctx['lng']} [{ctx['coord_source']}]"
                )
                store_headers = {
                    "store_id": ctx["store_id"],
                    "storeid": ctx["store_id"],
                    "store_ids": ",".join(ctx["store_ids"]),
                    "store_etas": json.dumps(ctx["store_etas"], separators=(",", ":")),
                }
                for kw in KEYWORDS:
                    save_name = f"search__{loc.slug}__{_slugify(kw)}"
                    raw_path = RAW_DIR / f"{save_name}.json"
                    if raw_path.exists() and not force:
                        print(f"  [skip] {kw} (raw exists)")
                        continue
                    payload = client.request_json(
                        "GET",
                        SEARCH_URL,
                        category="search",
                        params={"query": kw, "mode": "SHOW_ALL_RESULTS", "pageNumber": 0},
                        extra_headers=store_headers,
                        save_name=save_name,
                        meta={
                            "locality": loc.name,
                            "keyword": kw,
                            "store_id": ctx["store_id"],
                            "store_name": ctx["store_name"],
                        },
                    )
                    cnt = payload.get("pageProductCount", "?")
                    total = payload.get("totalProductCount", "?")
                    print(f"  [ok] {kw}: pageProductCount={cnt} total={total}")
    except (WafChallengeError, SessionExpiredError, RateLimitError) as exc:
        print(f"\n[BLOCKED] {exc}", file=sys.stderr)
        return 2
    return 0


def _cmd_parse() -> int:
    serp_csv, brand_csv = parse_raw_directory(RAW_DIR, OUTPUT_DIR, TARGET_BRAND)
    print(f"Wrote full SERP CSV -> {serp_csv}")
    print(f"Wrote {TARGET_BRAND} slice CSV -> {brand_csv}")
    return 0


def _cmd_verify() -> int:
    report = verify_csv(OUTPUT_DIR / "zepto_serps.csv", TARGET_BRAND)
    print(
        json.dumps(
            {
                "passed": report.passed,
                "total_rows": report.total_rows,
                "amul_rows": report.amul_rows,
                "pairs_covered": f"{report.pairs_covered}/{report.expected_pairs}",
                "store_ids_by_locality": {
                    k: sorted(v) for k, v in report.store_ids_by_locality.items()
                },
                "issues": report.issues,
            },
            indent=2,
        )
    )
    return 0 if report.passed else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Part 1: Zepto direct-API crawler")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_disc = sub.add_parser(
        "discover", help="Inspect Chrome DevTools HAR capture and extract endpoints/session"
    )
    p_disc.add_argument("--har", help="Path to .har file (defaults to newest in part1/captures/)")

    p_crawl = sub.add_parser(
        "crawl", help="Resolve all 3 Bengaluru stores and crawl all 10 keywords directly"
    )
    p_crawl.add_argument("--force", action="store_true", help="Re-fetch even if raw JSON exists")

    sub.add_parser("parse", help="Parse saved raw JSON responses in part1/raw/ into CSV outputs")
    sub.add_parser(
        "verify", help="Verify part1/output/zepto_serps.csv against schema and coverage checks"
    )

    args = ap.parse_args()
    if args.cmd == "discover":
        return _cmd_discover(args.har)
    if args.cmd == "crawl":
        return _cmd_crawl(args.force)
    if args.cmd == "parse":
        return _cmd_parse()
    if args.cmd == "verify":
        return _cmd_verify()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
