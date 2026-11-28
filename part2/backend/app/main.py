"""FastAPI REST API for QuickShelf / Peakfuel data trust, morning insights, and drill-downs."""

from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager
import os
import sqlite3
from typing import Iterator

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field

from .analytics import (
    get_drilldown,
    get_keyword_breakdown,
    get_morning_summary,
    get_store_and_city_breakdown,
    get_trends,
    warm_analytics_cache,
)
from .askbox import GeminiQuotaOrApiError, MissingApiKeyError, ask_question
from .checks import run_trust_checks
from .config import get_settings
from .db import connect_db, get_crawl_progress


class AskHistoryTurn(BaseModel):
    role: str
    content: str


class AskRequest(BaseModel):
    question: str
    history: list[AskHistoryTurn] = Field(default_factory=list)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.db_path.exists():
        try:
            with connect_db(settings.db_path, read_only=True) as conn:
                warm_analytics_cache(conn)
        except Exception:
            pass
    yield


app = FastAPI(title="Netr QuickShelf Peakfuel API", version="1.0.0", lifespan=lifespan)

_DEFAULT_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://frontend-wheat-xi-97.vercel.app",
]
_extra_origins = [
    o.strip().rstrip("/")
    for o in os.getenv("CORS_ORIGINS", "").split(",")
    if o.strip()
]

app.add_middleware(
    GZipMiddleware,
    minimum_size=500,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys([*_DEFAULT_ORIGINS, *_extra_origins])),
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@contextmanager
def _ro_conn() -> Iterator[sqlite3.Connection]:
    settings = get_settings()
    conn = connect_db(settings.db_path, read_only=True)
    try:
        yield conn
    finally:
        conn.close()


@app.get("/health")
def health() -> dict:
    settings = get_settings()
    if not settings.db_path.exists():
        return {"ok": False, "db_exists": False, "db_path": str(settings.db_path)}
    with _ro_conn() as conn:
        progress = get_crawl_progress(conn)
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    return {
        "ok": True,
        "db_exists": True,
        "journal_mode": journal_mode,
        "progress": progress,
    }


@app.get("/api/trust")
def api_trust() -> dict:
    with _ro_conn() as conn:
        return run_trust_checks(conn)


@app.get("/api/morning-summary")
def api_morning_summary(city: str | None = Query(default=None)) -> dict:
    with _ro_conn() as conn:
        return get_morning_summary(conn, city=city)


@app.get("/api/trends")
def api_trends(city: str | None = Query(default=None)) -> dict:
    with _ro_conn() as conn:
        return get_trends(conn, city=city)


@app.get("/api/keywords")
def api_keywords(city: str | None = Query(default=None)) -> dict:
    with _ro_conn() as conn:
        return get_keyword_breakdown(conn, city=city)


@app.get("/api/stores")
def api_stores() -> dict:
    with _ro_conn() as conn:
        return get_store_and_city_breakdown(conn)


@app.get("/api/dashboard")
def api_dashboard(city: str | None = Query(default=None)) -> dict:
    with _ro_conn() as conn:
        return {
            "trust": run_trust_checks(conn),
            "summary": get_morning_summary(conn, city=city),
            "trends": get_trends(conn, city=city),
            "keywords": get_keyword_breakdown(conn, city=city),
            "stores": get_store_and_city_breakdown(conn),
        }


@app.get("/api/cities")
def api_cities() -> dict:
    with _ro_conn() as conn:
        data = get_store_and_city_breakdown(conn)
        return {
            "excluded_store_ids": data["excluded_store_ids"],
            "duplicate_aliases": data["duplicate_aliases"],
            "cities": data["cities"],
        }


@app.get("/api/drilldown")
def api_drilldown(
    keyword: str | None = Query(default=None),
    store_id: str | None = Query(default=None),
    city: str | None = Query(default=None),
    day: str | None = Query(default=None),
    include_alias: bool = Query(default=False),
) -> dict:
    with _ro_conn() as conn:
        return get_drilldown(
            conn,
            keyword=keyword,
            store_id=store_id,
            city=city,
            day=day,
            include_alias=include_alias,
        )


@app.post("/api/ask")
def api_ask(payload: AskRequest) -> dict:
    settings = get_settings()
    if not settings.db_path.exists():
        raise HTTPException(status_code=503, detail="Database not initialized yet; run crawler first.")
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="Question must not be empty.")
    try:
        return ask_question(
            payload.question,
            db_path=settings.db_path,
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
            history=[turn.model_dump() for turn in payload.history],
        )
    except MissingApiKeyError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiQuotaOrApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ask-Box error: {type(exc).__name__}: {exc}") from exc
