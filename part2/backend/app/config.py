"""Runtime configuration for Part 2 QuickShelf pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PART2_DIR = BACKEND_DIR.parent
REPO_ROOT = PART2_DIR.parent
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "quickshelf.db"


def load_dotenv(env_path: Path = REPO_ROOT / ".env") -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


@dataclass(frozen=True)
class Settings:
    quickshelf_base_url: str
    db_path: Path
    target_brand: str
    gemini_api_key: str
    gemini_model: str


def get_settings() -> Settings:
    load_dotenv()
    return Settings(
        quickshelf_base_url=os.getenv("QUICKSHELF_BASE_URL", "http://127.0.0.1:8765").rstrip("/"),
        db_path=Path(os.getenv("PART2_DB_PATH", str(DEFAULT_DB_PATH))),
        target_brand=os.getenv("TARGET_BRAND", "Peakfuel"),
        gemini_api_key=os.getenv(
            "GEMINI_API_KEY",
            os.getenv("GOOGLE_API_KEY", os.getenv("LLM_API_KEY", "")),
        ),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3-flash-preview"),
    )
