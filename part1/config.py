"""Static configuration for the Part 1 Zepto Bengaluru crawl."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PART1_DIR = Path(__file__).resolve().parent
CAPTURES_DIR = PART1_DIR / "captures"
RAW_DIR = PART1_DIR / "raw"
OUTPUT_DIR = PART1_DIR / "output"
DISCOVERED_PATH = PART1_DIR / "discovered_endpoints.json"

TARGET_BRAND = "Amul"


@dataclass(frozen=True)
class Locality:
    slug: str
    name: str
    pincode: str
    query: str
    lat: float
    lng: float


LOCALITIES: tuple[Locality, ...] = (
    Locality(
        slug="koramangala",
        name="Koramangala 5th Block, 560095",
        pincode="560095",
        query="Koramangala 5th Block, Bengaluru, 560095",
        lat=12.9350872,
        lng=77.6159662,
    ),
    Locality(
        slug="whitefield",
        name="Whitefield (ITPL Main Road), 560066",
        pincode="560066",
        query="Whitefield ITPL Main Road, Bengaluru, 560066",
        lat=12.9850,
        lng=77.7366,
    ),
    Locality(
        slug="yelahanka",
        name="Yelahanka New Town, 560064",
        pincode="560064",
        query="Yelahanka New Town, Bengaluru, 560064",
        lat=13.1007,
        lng=77.5835,
    ),
)

KEYWORDS: tuple[str, ...] = (
    "protein bar",
    "peanut butter",
    "greek yogurt",
    "cold coffee",
    "energy drink",
    "dark chocolate",
    "muesli",
    "ice cream",
    "chips",
    "paneer",
)

CSV_COLUMNS: tuple[str, ...] = (
    "locality",
    "keyword",
    "position",
    "product",
    "brand",
    "sponsored",
    "price",
    "in_stock",
    "units_available",
    "store_id",
    "crawled_at",
)
