"""Verification checks for the Part 1 Zepto SERP CSV and Amul analysis slice."""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .config import CSV_COLUMNS, KEYWORDS, LOCALITIES, OUTPUT_DIR, TARGET_BRAND


@dataclass
class VerificationReport:
    passed: bool
    total_rows: int
    amul_rows: int
    pairs_covered: int
    expected_pairs: int
    store_ids_by_locality: dict[str, set[str]]
    issues: list[str]


def verify_csv(
    serp_csv: Path = OUTPUT_DIR / "zepto_serps.csv",
    target_brand: str = TARGET_BRAND,
) -> VerificationReport:
    issues: list[str] = []
    if not serp_csv.exists():
        return VerificationReport(
            passed=False,
            total_rows=0,
            amul_rows=0,
            pairs_covered=0,
            expected_pairs=len(LOCALITIES) * len(KEYWORDS),
            store_ids_by_locality={},
            issues=[f"Missing CSV file: {serp_csv}"],
        )

    with serp_csv.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != CSV_COLUMNS:
            issues.append(f"Header mismatch: got {reader.fieldnames}, expected {list(CSV_COLUMNS)}")
        rows = list(reader)

    if not rows:
        issues.append("CSV has zero data rows.")

    pairs: dict[tuple[str, str], list[int]] = defaultdict(list)
    store_ids: dict[str, set[str]] = defaultdict(set)
    amul_rows = 0

    for idx, row in enumerate(rows, start=1):
        loc = row.get("locality", "")
        kw = row.get("keyword", "")
        pairs[(loc, kw)].append(int(row["position"]) if str(row.get("position", "")).isdigit() else -1)
        if row.get("store_id"):
            store_ids[loc].add(row["store_id"])
        if row.get("sponsored") not in {"yes", "no"}:
            issues.append(f"Row {idx}: invalid sponsored value {row.get('sponsored')!r}")
        if row.get("in_stock") not in {"yes", "no"}:
            issues.append(f"Row {idx}: invalid in_stock value {row.get('in_stock')!r}")
        if not row.get("product") or not row.get("brand") or not row.get("crawled_at"):
            issues.append(f"Row {idx}: missing product, brand, or crawled_at")
        try:
            if float(row.get("price", "")) <= 0:
                issues.append(f"Row {idx}: non-positive price {row.get('price')!r}")
        except ValueError:
            issues.append(f"Row {idx}: invalid numeric price {row.get('price')!r}")
        if row.get("units_available", "") != "":
            try:
                if int(row["units_available"]) < 0:
                    issues.append(f"Row {idx}: negative units_available {row['units_available']!r}")
            except ValueError:
                issues.append(f"Row {idx}: invalid units_available {row['units_available']!r}")
        if target_brand.lower() in row.get("brand", "").lower():
            amul_rows += 1

    expected_pairs = {(loc.name, kw) for loc in LOCALITIES for kw in KEYWORDS}
    missing_pairs = sorted(expected_pairs - set(pairs.keys()))
    if missing_pairs:
        issues.append(f"Missing {len(missing_pairs)} locality×keyword pairs: {missing_pairs[:5]}")

    for pair, positions in pairs.items():
        if positions != list(range(1, len(positions) + 1)):
            issues.append(f"Non-sequential positions for {pair}: {positions[:10]}")

    all_stores = {sid for sids in store_ids.values() for sid in sids}
    if len(store_ids) == len(LOCALITIES) and len(all_stores) < 2:
        issues.append(
            f"All localities resolved to the same store_id ({all_stores}); location setting may not have taken effect."
        )

    slice_csv = serp_csv.parent / f"{target_brand.lower()}_slice.csv"
    if not slice_csv.exists():
        issues.append(f"Missing brand slice CSV: {slice_csv}")
    else:
        with slice_csv.open("r", encoding="utf-8", newline="") as sfh:
            slice_rows = list(csv.DictReader(sfh))
        if len(slice_rows) != amul_rows:
            issues.append(f"Brand slice row count ({len(slice_rows)}) != Amul count in SERP CSV ({amul_rows})")

    return VerificationReport(
        passed=len(issues) == 0,
        total_rows=len(rows),
        amul_rows=amul_rows,
        pairs_covered=len(pairs),
        expected_pairs=len(expected_pairs),
        store_ids_by_locality=dict(store_ids),
        issues=issues,
    )
