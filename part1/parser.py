"""Parse saved raw Zepto JSON payloads into full SERP CSV and Amul analysis slice."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .config import CSV_COLUMNS, OUTPUT_DIR, RAW_DIR, TARGET_BRAND


def _first_present(mapping: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return default


def _paise_to_rupees(raw_price: Any) -> float | str:
    """Zepto BFF search responses return prices in paise (e.g. 6300 -> 63.0)."""
    if raw_price is None or raw_price == "":
        return ""
    try:
        val = float(raw_price)
    except (TypeError, ValueError):
        return str(raw_price)
    return round(val / 100.0, 2)


def _extract_items_from_response(response_payload: Any) -> list[dict[str, Any]]:
    """Locate ranked product items inside Zepto search-federator-service responses."""
    if not isinstance(response_payload, dict):
        return []

    layout = response_payload.get("layout")
    if isinstance(layout, list):
        collected: list[dict[str, Any]] = []
        for widget in layout:
            if not isinstance(widget, dict):
                continue
            if widget.get("widgetId") != "PRODUCT_GRID":
                continue
            data = widget.get("data") or {}
            resolver = data.get("resolver") or {}
            res_data = resolver.get("data") or {}
            items = res_data.get("items") or []
            if isinstance(items, list):
                collected.extend(x for x in items if isinstance(x, dict) and "productResponse" in x)
        if collected:
            return collected

    for key in ("products", "items", "results", "productList"):
        val = response_payload.get(key)
        if isinstance(val, list) and val:
            return [x for x in val if isinstance(x, dict)]

    return []


def _is_sponsored(item: dict[str, Any], product_obj: dict[str, Any]) -> bool:
    meta = product_obj.get("meta") if isinstance(product_obj.get("meta"), dict) else {}
    if _first_present(item, "isSponsored", "sponsored", "isAd", "ad", default=False):
        return True
    if _first_present(product_obj, "isSponsored", "sponsored", "isAd", "ad", default=False):
        return True
    if meta.get("is_fly_wheel_ad") or meta.get("ads_flywheel_new_position"):
        return True
    tags = product_obj.get("productCardTags")
    if isinstance(tags, dict):
        for slot_tags in tags.values():
            if isinstance(slot_tags, list):
                for tag in slot_tags:
                    if isinstance(tag, dict) and str(tag.get("tagType", "")).upper() in {"AD", "SPONSORED"}:
                        return True
    return False


def _normalize_row(
    item: dict[str, Any],
    *,
    locality: str,
    keyword: str,
    fallback_position: int,
    default_store_id: str,
    crawled_at: str,
) -> dict[str, Any]:
    product_obj = item.get("productResponse") or item.get("product") or item
    product_meta = (
        product_obj.get("product") if isinstance(product_obj.get("product"), dict) else product_obj
    )
    variant_meta = (
        product_obj.get("productVariant")
        if isinstance(product_obj.get("productVariant"), dict)
        else {}
    )

    raw_pos = item.get("position")
    position = int(raw_pos) + 1 if isinstance(raw_pos, int) else fallback_position

    title = _first_present(product_meta, "name", "title", "productName", default="")
    brand = _first_present(product_meta, "brand", "brandName", default="")
    if not brand and isinstance(product_meta.get("brand"), dict):
        brand = product_meta["brand"].get("name", "")

    raw_price = _first_present(
        product_obj,
        "discountedSellingPrice",
        "sellingPrice",
        "price",
        "mrp",
        default=_first_present(variant_meta, "discountedSellingPrice", "sellingPrice", "mrp"),
    )
    out_of_stock = _first_present(product_obj, "outOfStock", "isOutOfStock", default=None)
    in_stock_val = _first_present(product_obj, "inStock", "available", default=None)
    if in_stock_val is None and out_of_stock is not None:
        in_stock_val = not bool(out_of_stock)

    units_avail = _first_present(
        product_obj,
        "availableQuantity",
        "stockQuantity",
        "inventory",
        "unitsAvailable",
        default="",
    )
    store_id = str(
        _first_present(product_obj, "storeId", "store_id", default=default_store_id)
    )

    return {
        "locality": locality,
        "keyword": keyword,
        "position": position,
        "product": str(title).strip(),
        "brand": str(brand).strip(),
        "sponsored": "yes" if _is_sponsored(item, product_obj) else "no",
        "price": _paise_to_rupees(raw_price),
        "in_stock": "yes" if in_stock_val is True else ("no" if in_stock_val is False else ""),
        "units_available": "" if units_avail is None else units_avail,
        "store_id": store_id,
        "crawled_at": crawled_at,
    }


def parse_raw_directory(
    raw_dir: Path = RAW_DIR,
    output_dir: Path = OUTPUT_DIR,
    target_brand: str = TARGET_BRAND,
) -> tuple[Path, Path]:
    """Parse all search raw envelopes into full SERP CSV and brand analysis slice."""
    output_dir.mkdir(parents=True, exist_ok=True)
    serp_csv = output_dir / "zepto_serps.csv"
    brand_csv = output_dir / f"{target_brand.lower()}_slice.csv"

    all_rows: list[dict[str, Any]] = []
    for raw_file in sorted(raw_dir.glob("search__*.json")):
        envelope = json.loads(raw_file.read_text(encoding="utf-8"))
        meta = envelope.get("meta", {})
        locality = meta.get("locality", "")
        keyword = meta.get("keyword", "")
        store_id = meta.get("store_id", "")
        crawled_at = envelope.get("crawled_at", "")

        items = _extract_items_from_response(envelope.get("response", {}))
        for idx, item in enumerate(items, start=1):
            all_rows.append(
                _normalize_row(
                    item,
                    locality=locality,
                    keyword=keyword,
                    fallback_position=idx,
                    default_store_id=store_id,
                    crawled_at=crawled_at,
                )
            )

    _write_csv(serp_csv, all_rows)
    brand_rows = [r for r in all_rows if target_brand.lower() in r["brand"].lower()]
    _write_csv(brand_csv, brand_rows)
    return serp_csv, brand_csv


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(CSV_COLUMNS))
        writer.writeheader()
        writer.writerows(rows)
