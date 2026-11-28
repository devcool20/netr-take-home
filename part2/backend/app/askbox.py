"""Gemini-powered Ask-Box with deterministic analytics tools, guarded read-only SQL, and evidence traces."""

from __future__ import annotations

import inspect
import json
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable, Protocol

# Prevent Windows gRPC c-ares DNS lookup failures while preserving gRPC thought_signature on Gemini 3 tool calls.
os.environ.setdefault("GRPC_DNS_RESOLVER", "native")

import google.generativeai as genai
from google.api_core import exceptions as google_exceptions

from .analytics import (
    _compute_competitor_attribution,
    _get_oos_alerts,
    _load_measured_top8_context,
    get_drilldown,
    get_keyword_breakdown,
    get_morning_summary,
    get_store_and_city_breakdown,
    get_trends,
)
from .checks import run_trust_checks
from .db import connect_db

MAX_SQL_ROWS = 100
MAX_TOOL_ROUNDS = 6

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|VACUUM|REINDEX|PRAGMA|EXEC|ANALYZE)\b",
    re.IGNORECASE,
)

SYSTEM_PROMPT = """You are PeakFuel's QuickShelf Analytics Assistant.

Intent handling:
- If the user sends a casual greeting, small talk, thanks, or non-data/off-topic message (e.g., "Hi", "Hello", "Good morning", "Thanks", "What can you do?", "Tell me a joke", "What's the weather?"): Do NOT call analytics tools and do NOT summarize or dump the daily report. Respond naturally in 1-2 sentences as PeakFuel's QuickShelf assistant and suggest 2-3 example questions they can ask (for example: "How did we do on protein bar this week?", "Why did we lose ground in Bengaluru?", or "Can we trust November 9 data?").
- For follow-up confirmations or short replies referencing the prior turn (e.g., "yes", "ok", "sure", "go ahead", "please do", "what about Pune?"): Resolve what you offered or discussed in the conversation history, immediately call the relevant analytics tools, and deliver the full grounded analysis without asking for confirmation again.
- If the user asks any actual data or analytics question (metrics, Share of Voice, DCG, stockouts/OOS, stores, cities, keywords, competitors, SERP positions, trends, SQL queries, or data coverage/trust): Always call one or more tools before answering using ONLY verified data returned by your tools.

Strict rules for data questions:
1. Always call one or more tools before answering any data question. Never invent or extrapolate metrics.
2. Keep Organic Top-8 Share of Voice (%) and Sponsored Top-8 Share of Voice (%) strictly separate.
3. Follow Stock-First attribution: for any performance or drop question, directly call get_oos_stock_alerts (never ask the user if you should fetch alerts) so you report in-stock %, specific affected SKUs, and store names before blaming competition.
4. Respect data trust rules:
   - Store S07 (Indiranagar 100ft Rd) is a duplicate alias of S03 (Indiranagar) and is excluded from city/overall metrics.
   - On 2026-11-09, stores S01, S02, S04, S05, S06 failed Pages 2-3 (HTTP 502), so Full-SERP depth is 97.02% measured, while Top-8 (Page 1) is 100.0% valid. Never report unmeasured Pages 2-3 as zero.
   - Pune 'matcha powder' (70 slices across S08-S12) legitimately returned total=0 (no catalog supply), not a crawl error.
5. Cite specific store names and IDs (e.g., Whitefield / S04), keywords, dates, and exact numbers from tool outputs."""

_CASUAL_PHRASE_PATTERN = re.compile(
    r"^(?:"
    r"hi+|hello+|hey+|helo|yo|hola|namaste|greetings|gm"
    r"|(?:hi|hello|hey)(?:\s+there)?"
    r"|good\s+(?:morning|afternoon|evening)"
    r"|how\s+are\s+(?:you|u)(?:\s+doing)?"
    r"|how\s+(?:is|s)\s+it\s+going"
    r"|what(?:\s+is|\s+s)?\s+up|sup"
    r"|thanks|thank\s+(?:you|u)(?:\s+(?:very|so)\s+much)?|thx|ty"
    r"|ok|okay|k|cool|nice|great|awesome|got\s+it|sounds\s+good"
    r"|bye|goodbye|see\s+(?:you|ya)"
    r"|help|who\s+are\s+you|what\s+are\s+you|what\s+can\s+you\s+(?:do|help(?:\s+with)?)"
    r"|how\s+(?:can\s+you\s+help(?:\s+me)?|do\s+i\s+use\s+this|do\s+you\s+work)"
    r")(?:\s+(?:peakfuel|quickshelf|assistant|bot|there))?$"
)

_FOLLOWUP_ACK_PHRASES = {
    "ok",
    "okay",
    "k",
    "cool",
    "nice",
    "great",
    "awesome",
    "got it",
    "sounds good",
    "yes",
    "yeah",
    "yep",
    "sure",
    "go ahead",
    "please",
    "do it",
}


def is_casual_conversational(question: str, *, has_history: bool = False) -> bool:
    """Return True for standalone greetings/small talk; never treat follow-up confirmations as casual."""
    normalized = re.sub(r"[^\w\s]", " ", question.lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        return False
    if has_history and normalized in _FOLLOWUP_ACK_PHRASES:
        return False
    return bool(_CASUAL_PHRASE_PATTERN.fullmatch(normalized))


MAX_HISTORY_TURNS = 10


def _normalize_history(history: list[dict[str, str]] | None) -> list[dict[str, Any]]:
    """Convert [{role, content}] history into Gemini start_chat entries (last ~10 turns)."""
    if not history:
        return []
    cleaned: list[dict[str, Any]] = []
    for item in history:
        if not isinstance(item, dict):
            continue
        role_raw = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", "")).strip()
        if not content or role_raw not in ("user", "assistant", "model"):
            continue
        sdk_role = "model" if role_raw in ("assistant", "model") else "user"
        cleaned.append({"role": sdk_role, "parts": [content]})
    cleaned = cleaned[-(MAX_HISTORY_TURNS * 2) :]
    while cleaned and cleaned[0]["role"] != "user":
        cleaned.pop(0)
    return cleaned


class MissingApiKeyError(RuntimeError):
    """Raised when no Gemini API key is configured in the environment."""


class UnsafeSqlError(ValueError):
    """Raised when a SQL query violates read-only SELECT-only constraints."""


def validate_read_only_sql(sql: str) -> str:
    """Ensure SQL is a single read-only SELECT or WITH query."""
    cleaned = sql.strip()
    if not cleaned:
        raise UnsafeSqlError("SQL query is empty.")
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if ";" in cleaned:
        raise UnsafeSqlError("Multiple SQL statements are not allowed.")
    if "--" in cleaned or "/*" in cleaned:
        raise UnsafeSqlError("SQL comments are not allowed in guarded queries.")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise UnsafeSqlError("Only SELECT or WITH queries are allowed.")
    match = FORBIDDEN_SQL_PATTERN.search(cleaned)
    if match:
        raise UnsafeSqlError(f"Forbidden SQL keyword detected: {match.group(1).upper()}")
    return cleaned


def run_read_only_sql_tool(db_path: Path, sql: str) -> dict[str, Any]:
    """Execute a validated read-only SELECT query on a separate read-only SQLite connection."""
    cleaned = validate_read_only_sql(sql)
    ro_conn = connect_db(db_path, read_only=True)
    try:
        cur = ro_conn.execute(cleaned)
        rows = cur.fetchmany(MAX_SQL_ROWS + 1)
        truncated = len(rows) > MAX_SQL_ROWS
        if truncated:
            rows = rows[:MAX_SQL_ROWS]
        col_names = [d[0] for d in (cur.description or [])]
        records = [dict(zip(col_names, tuple(r))) for r in rows]
    except sqlite3.Error as exc:
        return {"ok": False, "error": f"sqlite_error: {exc}", "sql": cleaned}
    finally:
        ro_conn.close()

    warnings: list[str] = []
    lowered = cleaned.lower()
    if ("serp_results" in lowered or "crawl_slices" in lowered) and "s07" not in lowered:
        warnings.append(
            "Reminder: S07 is a duplicate alias of S03; exclude store_id != 'S07' for city/overall totals."
        )
    return {
        "ok": True,
        "sql": cleaned,
        "row_count": len(records),
        "truncated_at_limit": truncated,
        "rows": records,
        "warnings": warnings,
    }


def build_trust_warnings(trust: dict[str, Any]) -> list[str]:
    """Extract concise, human-readable trust/coverage warnings from checks.py."""
    cov = trust["coverage"]
    warnings: list[str] = []
    if trust["duplicate_aliases"]:
        aliases = ", ".join(
            f"{a['alias_store_id']} ({a['alias_name']}) -> {a['canonical_store_id']} ({a['canonical_name']})"
            for a in trust["duplicate_aliases"]
        )
        warnings.append(
            f"Duplicate store alias excluded from city/overall metrics: {aliases}."
        )
    if cov["partial_page1_valid_slices"] > 0:
        details = trust["partial_page2_3_failures"][0]
        warnings.append(
            f"Top-8 (Page 1) coverage is {cov['top8_coverage_pct']}%; Full-SERP (Pages 1-3) is "
            f"{cov['full_serp_coverage_pct']}% due to {cov['partial_page1_valid_slices']} HTTP 502 "
            f"Pages 2-3 failures on {details['day']} ({', '.join(details['stores'])}). Unmeasured pages are excluded, never zeroed."
        )
    if cov["top8_unmeasured_slices"] > 0:
        warnings.append(
            f"{cov['top8_unmeasured_slices']} Top-8 slices are unmeasured and excluded from denominators."
        )
    if cov["legitimate_empty_slices"] > 0:
        warnings.append(
            f"{cov['legitimate_empty_slices']} slices (e.g. Pune 'matcha powder') legitimately returned total=0."
        )
    return warnings


class ToolRegistry:
    """Deterministic analytics & guarded SQL tools bound to a DB connection."""

    def __init__(self, conn: sqlite3.Connection, db_path: Path) -> None:
        self.conn = conn
        self.db_path = db_path
        self.trust = run_trust_checks(conn)

    def get_trust_report(self) -> dict[str, Any]:
        return self.trust

    def get_morning_summary_tool(self) -> dict[str, Any]:
        return get_morning_summary(self.conn)

    def get_daily_trends_tool(
        self, start_day: str | None = None, end_day: str | None = None
    ) -> dict[str, Any]:
        data = get_trends(self.conn)
        daily = data["daily"]
        if start_day:
            daily = [d for d in daily if d["day"] >= start_day]
        if end_day:
            daily = [d for d in daily if d["day"] <= end_day]
        return {
            "day_range": data["day_range"],
            "excluded_store_ids": data["excluded_store_ids"],
            "daily": daily,
        }

    def get_keyword_performance(
        self, keyword: str | None = None, city: str | None = None
    ) -> dict[str, Any]:
        data = get_keyword_breakdown(self.conn, city=city)
        kws = data["keywords"]
        if keyword:
            target = keyword.strip().lower()
            kws = [k for k in kws if k["keyword"].lower() == target]
        return {
            "city": city,
            "excluded_store_ids": data["excluded_store_ids"],
            "keywords": kws,
        }

    def get_store_and_city_performance(
        self, city: str | None = None, store_id: str | None = None
    ) -> dict[str, Any]:
        data = get_store_and_city_breakdown(self.conn)
        cities = data["cities"]
        stores = data["stores"]
        if city:
            cities = [c for c in cities if c["city"].lower() == city.strip().lower()]
            stores = [s for s in stores if s["city"].lower() == city.strip().lower()]
        if store_id:
            stores = [s for s in stores if s["store_id"].upper() == store_id.strip().upper()]
        return {
            "excluded_store_ids": data["excluded_store_ids"],
            "duplicate_aliases": data["duplicate_aliases"],
            "cities": cities,
            "stores": stores,
        }

    def get_oos_stock_alerts_tool(
        self,
        city: str | None = None,
        keyword: str | None = None,
        store_id: str | None = None,
    ) -> dict[str, Any]:
        days = self.trust["dimensions"]["day_range"]
        latest_day = days[-1] if days else ""
        stock = _get_oos_alerts(
            self.conn,
            excluded_store_ids=self.trust["excluded_store_ids"],
            latest_day=latest_day,
        )
        alerts = stock["alerts"]
        if city:
            alerts = [a for a in alerts if a["city"].lower() == city.strip().lower()]
        if keyword:
            alerts = [a for a in alerts if a["keyword"].lower() == keyword.strip().lower()]
        if store_id:
            alerts = [a for a in alerts if a["store_id"].upper() == store_id.strip().upper()]
        return {
            "latest_day": latest_day,
            "overall_in_stock_pct": stock["overall_in_stock_pct"],
            "top8_in_stock_pct": stock["top8_in_stock_pct"],
            "total_oos_appearances": stock["total_oos_appearances"],
            "alerts_matched": len(alerts),
            "alerts": alerts,
        }

    def get_competitor_shifts_tool(
        self, city: str | None = None, keyword: str | None = None
    ) -> dict[str, Any]:
        excluded = self.trust["excluded_store_ids"]
        slices, rows_by_slice = _load_measured_top8_context(self.conn, excluded_store_ids=excluded)
        all_days = sorted({k[2] for k in slices})
        latest_day = all_days[-1] if all_days else ""
        stock = _get_oos_alerts(self.conn, excluded_store_ids=excluded, latest_day=latest_day)
        findings = _compute_competitor_attribution(
            slices, rows_by_slice, stock["alerts"], days=all_days
        )
        if city:
            findings = [f for f in findings if f["city"].lower() == city.strip().lower()]
        if keyword:
            findings = [f for f in findings if f["keyword"].lower() == keyword.strip().lower()]
        return {"excluded_store_ids": excluded, "findings": findings}

    def get_serp_drilldown_tool(
        self,
        keyword: str | None = None,
        store_id: str | None = None,
        city: str | None = None,
        day: str | None = None,
    ) -> dict[str, Any]:
        return get_drilldown(
            self.conn, keyword=keyword, store_id=store_id, city=city, day=day
        )

    def run_read_only_sql(self, sql: str) -> dict[str, Any]:
        return run_read_only_sql_tool(self.db_path, sql)

    def dispatch(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        handlers: dict[str, Callable[..., dict[str, Any]]] = {
            "get_trust_report": self.get_trust_report,
            "get_morning_summary": self.get_morning_summary_tool,
            "get_daily_trends": self.get_daily_trends_tool,
            "get_keyword_performance": self.get_keyword_performance,
            "get_store_and_city_performance": self.get_store_and_city_performance,
            "get_oos_stock_alerts": self.get_oos_stock_alerts_tool,
            "get_competitor_shifts": self.get_competitor_shifts_tool,
            "get_serp_drilldown": self.get_serp_drilldown_tool,
            "run_read_only_sql": self.run_read_only_sql,
        }
        fn = handlers.get(name)
        if fn is None:
            return {"error": f"Unknown tool: {name}"}
        try:
            return fn(**args)
        except TypeError as exc:
            return {"error": f"Invalid arguments for {name}: {exc}"}


def _gemini_tools_spec() -> Any:
    p = genai.protos
    t_str = p.Type.STRING
    t_obj = p.Type.OBJECT

    def _decl(name: str, desc: str, props: dict[str, tuple[Any, str]], required: list[str] | None = None) -> Any:
        schema_props = {
            k: p.Schema(type=ptype, description=pdesc) for k, (ptype, pdesc) in props.items()
        }
        return p.FunctionDeclaration(
            name=name,
            description=desc,
            parameters=p.Schema(
                type=t_obj,
                properties=schema_props,
                required=required or [],
            ),
        )

    decls = [
        _decl(
            "get_trust_report",
            "Get data quality checks, Top-8 vs Pages 2-3 coverage, S03/S07 alias exclusion, 2026-11-09 502 partial slices, and legitimate empty searches.",
            {},
        ),
        _decl(
            "get_morning_summary",
            "Get Peakfuel executive morning summary: latest day Top-8 Organic vs Sponsored SOV, DCG, deltas vs previous day & Week 1, top OOS alerts, and competitor attribution.",
            {},
        ),
        _decl(
            "get_daily_trends",
            "Get daily Peakfuel Top-8 Organic SOV %, Sponsored SOV %, DCG, In-Stock %, and partial slice counts across 2026-11-01 to 2026-11-14.",
            {
                "start_day": (t_str, "Optional YYYY-MM-DD start date"),
                "end_day": (t_str, "Optional YYYY-MM-DD end date"),
            },
        ),
        _decl(
            "get_keyword_performance",
            "Get Peakfuel Top-8 Organic/Sponsored SOV, DCG, deltas, and top competitor by keyword (optionally filtered by keyword and/or city).",
            {
                "keyword": (t_str, "Optional keyword name, e.g. 'protein bar'"),
                "city": (t_str, "Optional city name, e.g. 'Bengaluru' or 'Pune'"),
            },
        ),
        _decl(
            "get_store_and_city_performance",
            "Get Peakfuel Top-8 SOV and DCG broken down by city and store (with S07 flagged as duplicate alias of S03).",
            {
                "city": (t_str, "Optional city filter: 'Bengaluru' or 'Pune'"),
                "store_id": (t_str, "Optional store_id filter, e.g. 'S04'"),
            },
        ),
        _decl(
            "get_oos_stock_alerts",
            "Get stock-first in-stock % and chronic Peakfuel out-of-stock (OOS) SKU alerts.",
            {
                "city": (t_str, "Optional city filter"),
                "keyword": (t_str, "Optional keyword filter"),
                "store_id": (t_str, "Optional store_id filter"),
            },
        ),
        _decl(
            "get_competitor_shifts",
            "Get competitor attribution: which competitor gained Peakfuel Top-8 slots, where, since which day, and whether Peakfuel OOS occurred first.",
            {
                "city": (t_str, "Optional city filter"),
                "keyword": (t_str, "Optional keyword filter"),
            },
        ),
        _decl(
            "get_serp_drilldown",
            "Inspect exact ranked SERP product rows and slice coverage/validity flags for specific keyword, store_id, city, and/or day.",
            {
                "keyword": (t_str, "Optional keyword"),
                "store_id": (t_str, "Optional store_id"),
                "city": (t_str, "Optional city"),
                "day": (t_str, "Optional YYYY-MM-DD day"),
            },
        ),
        _decl(
            "run_read_only_sql",
            "Run a read-only SELECT query on SQLite tables (stores, keywords, crawl_slices, crawl_pages, serp_results). Always filter store_id != 'S07' for city/overall totals.",
            {"sql": (t_str, "A single read-only SELECT or WITH SQLite query")},
            required=["sql"],
        ),
    ]
    return p.Tool(function_declarations=decls)


def _summarize_tool_result(tool_name: str, result: dict[str, Any]) -> str:
    if "error" in result:
        return f"error: {result['error']}"
    if tool_name == "run_read_only_sql":
        return f"SQL returned {result.get('row_count', 0)} row(s)"
    if tool_name == "get_trust_report":
        cov = result.get("coverage", {})
        return f"Top-8 {cov.get('top8_coverage_pct')}%, Full-SERP {cov.get('full_serp_coverage_pct')}%"
    if tool_name == "get_morning_summary":
        latest = result.get("kpis", {}).get("latest", {})
        return (
            f"Latest {result.get('latest_day')}: Org SOV {latest.get('organic_sov_pct')}%, "
            f"Spon SOV {latest.get('sponsored_sov_pct')}%, DCG {latest.get('top8_dcg')}"
        )
    if tool_name == "get_oos_stock_alerts":
        return f"In-stock {result.get('overall_in_stock_pct')}%, {result.get('alerts_matched', 0)} alert(s)"
    if tool_name == "get_competitor_shifts":
        return f"{len(result.get('findings', []))} competitor shift finding(s)"
    if tool_name == "get_keyword_performance":
        return f"{len(result.get('keywords', []))} keyword record(s)"
    if tool_name == "get_store_and_city_performance":
        return f"{len(result.get('cities', []))} city, {len(result.get('stores', []))} store record(s)"
    if tool_name == "get_daily_trends":
        return f"{len(result.get('daily', []))} daily point(s)"
    if tool_name == "get_serp_drilldown":
        return f"{len(result.get('slices', []))} slice(s), {len(result.get('results', []))} SERP row(s)"
    return "ok"


def _compute_grounding_check(
    answer: str,
    evidence: list[dict[str, Any]],
    trust_warnings: list[str] | None = None,
) -> dict[str, Any]:
    """Verify numbers cited in the answer appear in deterministic tool outputs or trust warnings."""
    blob = json.dumps(
        [e.get("output_preview") or e.get("raw_output") for e in evidence] + (trust_warnings or []),
        default=str,
    )
    blob_nums: set[float] = set()
    for btok in re.findall(r"-?\d+(?:\.\d+)?", blob):
        try:
            blob_nums.add(round(float(btok), 4))
        except ValueError:
            pass

    cited_numbers = re.findall(r"\b\d+(?:\.\d+)?%?", answer)
    meaningful = []
    for tok in cited_numbers:
        clean = tok.rstrip("%")
        if "." in clean or len(clean) >= 2:
            meaningful.append(clean)

    matched: list[str] = []
    unmatched: list[str] = []
    for n in dict.fromkeys(meaningful):
        is_match = n in blob
        if not is_match:
            try:
                val = round(float(n), 4)
                is_match = val in blob_nums or (-val in blob_nums)
                if not is_match and "." in n:
                    decimals = len(n.split(".")[1])
                    is_match = any(round(abs(b), decimals) == val for b in blob_nums)
            except ValueError:
                pass
        (matched if is_match else unmatched).append(n)

    return {
        "tools_executed": len(evidence),
        "cited_numbers_checked": len(matched) + len(unmatched),
        "matched_numbers": matched,
        "unmatched_numbers": unmatched,
    }


class AskBoxRunner(Protocol):
    def run(
        self,
        question: str,
        registry: ToolRegistry,
        trust_warnings: list[str],
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, list[dict[str, Any]], str]:
        ...


class GeminiQuotaOrApiError(RuntimeError):
    """Raised when Gemini API returns 429 quota or upstream API error across candidate models."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


FALLBACK_GEMINI_MODELS = ("gemini-3.1-flash-lite-preview", "gemini-3-flash-preview")


class GeminiAskBoxRunner:
    """Runs multi-turn tool calling against the Google Gemini SDK."""

    def __init__(self, api_key: str, model_name: str = "gemini-3-flash-preview") -> None:
        if not api_key:
            raise MissingApiKeyError(
                "GEMINI_API_KEY (or GOOGLE_API_KEY / LLM_API_KEY) is not set in the environment."
            )
        self.api_key = api_key
        self.model_name = model_name

    def _run_with_model(
        self,
        model_name: str,
        question: str,
        registry: ToolRegistry,
        trust_warnings: list[str],
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, list[dict[str, Any]], str]:
        genai.configure(api_key=self.api_key)
        model = genai.GenerativeModel(
            model_name=model_name,
            system_instruction=SYSTEM_PROMPT,
            tools=[_gemini_tools_spec()],
        )
        sdk_history = _normalize_history(history)
        chat = model.start_chat(history=sdk_history, enable_automatic_function_calling=False)

        req_opts: dict[str, Any] = {"timeout": 30, "retry": None}
        send_kwargs: dict[str, Any] = {"request_options": req_opts}
        if is_casual_conversational(question, has_history=bool(sdk_history)):
            prompt = f"User message: {question}"
            send_kwargs["tool_config"] = genai.protos.ToolConfig(
                function_calling_config=genai.protos.FunctionCallingConfig(
                    mode=genai.protos.FunctionCallingConfig.Mode.NONE
                )
            )
        else:
            prompt = (
                f"User message: {question}\n\n"
                f"Active data trust context (apply when answering data questions):\n- "
                + "\n- ".join(trust_warnings)
            )
        response = chat.send_message(prompt, **send_kwargs)
        evidence: list[dict[str, Any]] = []

        for _ in range(MAX_TOOL_ROUNDS):
            parts = response.candidates[0].content.parts if response.candidates else []
            fn_calls = [pt.function_call for pt in parts if getattr(pt, "function_call", None) and pt.function_call.name]
            if not fn_calls:
                break

            response_parts = []
            for fc in fn_calls:
                args = {k: v for k, v in dict(fc.args).items()} if fc.args else {}
                t0 = time.perf_counter()
                result = registry.dispatch(fc.name, args)
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                evidence.append(
                    {
                        "tool": fc.name,
                        "args": args,
                        "summary": _summarize_tool_result(fc.name, result),
                        "duration_ms": elapsed_ms,
                        "raw_output": result,
                    }
                )
                response_parts.append(
                    genai.protos.Part(
                        function_response=genai.protos.FunctionResponse(
                            name=fc.name,
                            response={"result": result},
                        )
                    )
                )
            response = chat.send_message(response_parts, request_options=req_opts)

        text_parts = [
            pt.text
            for pt in (response.candidates[0].content.parts if response.candidates else [])
            if getattr(pt, "text", None)
        ]
        answer = "\n".join(text_parts).strip()
        return answer, evidence, model_name

    def run(
        self,
        question: str,
        registry: ToolRegistry,
        trust_warnings: list[str],
        history: list[dict[str, str]] | None = None,
    ) -> tuple[str, list[dict[str, Any]], str]:
        candidates = list(dict.fromkeys([self.model_name, *FALLBACK_GEMINI_MODELS]))
        last_err: Exception | None = None
        last_status = 502

        for candidate in candidates:
            try:
                return self._run_with_model(
                    candidate, question, registry, trust_warnings, history=history
                )
            except google_exceptions.ResourceExhausted as exc:
                last_err = exc
                last_status = 429
                continue
            except google_exceptions.NotFound as exc:
                last_err = exc
                last_status = 502
                continue
            except (google_exceptions.DeadlineExceeded, google_exceptions.ServiceUnavailable) as exc:
                last_err = exc
                last_status = 504
                continue
            except google_exceptions.GoogleAPIError as exc:
                last_err = exc
                last_status = 502
                break

        raise GeminiQuotaOrApiError(
            f"Gemini API error ({type(last_err).__name__}): {str(last_err)[:300]}",
            status_code=last_status,
        ) from last_err


def ask_question(
    question: str,
    *,
    db_path: Path,
    api_key: str = "",
    model_name: str = "gemini-3-flash-preview",
    runner: AskBoxRunner | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Answer a brand manager question with tool-grounded evidence and trust warnings."""
    q = question.strip()
    if not q:
        raise ValueError("Question must not be empty.")

    conn = connect_db(db_path, read_only=True)
    try:
        registry = ToolRegistry(conn, db_path)
        trust_warnings = build_trust_warnings(registry.trust)
        active_runner = runner or GeminiAskBoxRunner(api_key=api_key, model_name=model_name)
        run_params = inspect.signature(active_runner.run).parameters
        if "history" in run_params:
            answer, raw_evidence, used_model = active_runner.run(
                q, registry, trust_warnings, history=history
            )
        else:
            answer, raw_evidence, used_model = active_runner.run(q, registry, trust_warnings)
    finally:
        conn.close()

    effective_trust_warnings = trust_warnings if raw_evidence else []
    grounding = _compute_grounding_check(answer, raw_evidence, effective_trust_warnings)
    formatted_evidence = []
    for item in raw_evidence:
        raw_out = item.get("raw_output", {})
        preview = json.dumps(raw_out, ensure_ascii=False)
        if len(preview) > 1200:
            preview = preview[:1200] + "...(truncated)"
        formatted_evidence.append(
            {
                "tool": item["tool"],
                "args": item.get("args", {}),
                "summary": item.get("summary", ""),
                "duration_ms": item.get("duration_ms", 0.0),
                "output_preview": preview,
            }
        )

    return {
        "question": q,
        "answer": answer,
        "evidence": formatted_evidence,
        "grounding_check": grounding,
        "trust_warnings": effective_trust_warnings,
        "model": used_model,
    }
