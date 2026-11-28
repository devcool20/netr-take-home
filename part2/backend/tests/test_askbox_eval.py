"""Evaluation suite for Ask-Box grounding, SQL safety guards, API route, and optional live Gemini runs."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.askbox import (  # noqa: E402
    GeminiAskBoxRunner,
    ToolRegistry,
    UnsafeSqlError,
    ask_question,
    is_casual_conversational,
    run_read_only_sql_tool,
    validate_read_only_sql,
)
from app.config import get_settings  # noqa: E402
from app.db import connect_db  # noqa: E402
from app.main import app  # noqa: E402

REAL_DB = BACKEND_DIR / "data" / "quickshelf.db"


def _has_live_gemini_key() -> bool:
    s = get_settings()
    return bool(s.gemini_api_key)


class _DeterministicEvalRunner:
    """Offline CI runner that routes each eval question to real tools and builds a grounded answer."""

    def __init__(self, plan_fn: Any) -> None:
        self.plan_fn = plan_fn

    def run(
        self,
        question: str,
        registry: ToolRegistry,
        trust_warnings: list[str],
    ) -> tuple[str, list[dict[str, Any]], str]:
        evidence: list[dict[str, Any]] = []
        calls = self.plan_fn(question)
        outputs: dict[str, dict[str, Any]] = {}
        for tool_name, args in calls:
            res = registry.dispatch(tool_name, args)
            outputs[tool_name] = res
            evidence.append(
                {
                    "tool": tool_name,
                    "args": args,
                    "summary": f"{tool_name} executed",
                    "duration_ms": 1.0,
                    "raw_output": res,
                }
            )
        answer = self.plan_fn(question, outputs=outputs)
        return answer, evidence, "deterministic-ci-eval"


@pytest.mark.skipif(not REAL_DB.exists(), reason="Real crawled quickshelf.db not present")
def test_sql_guard_blocks_unsafe_queries() -> None:
    unsafe_queries = [
        "",
        "DELETE FROM serp_results",
        "DROP TABLE stores;",
        "UPDATE keywords SET monthly_searches = 1",
        "INSERT INTO stores VALUES ('S99','X','Y',0,0)",
        "PRAGMA journal_mode=DELETE",
        "ATTACH DATABASE 'x.db' AS x",
        "SELECT * FROM stores; DROP TABLE stores",
        "SELECT * FROM stores -- comment",
        "/* block */ SELECT * FROM stores",
    ]
    for q in unsafe_queries:
        with pytest.raises(UnsafeSqlError):
            validate_read_only_sql(q)

    res = run_read_only_sql_tool(
        REAL_DB,
        "SELECT store_id, name, city FROM stores WHERE store_id != 'S07' ORDER BY store_id",
    )
    assert res["ok"] is True
    assert res["row_count"] == 11
    assert all(r["store_id"] != "S07" for r in res["rows"])


@pytest.mark.skipif(not REAL_DB.exists(), reason="Real crawled quickshelf.db not present")
def test_askbox_10_realistic_brand_manager_evals() -> None:
    conn = connect_db(REAL_DB, read_only=True)
    # Independent ground-truth SQL checks against quickshelf.db
    gt_latest_day = conn.execute("SELECT MAX(day) FROM crawl_slices").fetchone()[0]
    gt_p001_oos_s04 = conn.execute(
        "SELECT COUNT(*) FROM serp_results WHERE store_id='S04' AND keyword='protein bar' AND product_id='P001' AND in_stock=0"
    ).fetchone()[0]
    gt_pune_matcha_empty = conn.execute(
        """
        SELECT COUNT(*) FROM crawl_slices cs
        JOIN stores st ON st.store_id = cs.store_id
        WHERE st.city='Pune' AND cs.keyword='matcha powder' AND cs.status='complete' AND cs.expected_total=0
        """
    ).fetchone()[0]
    gt_s03_rows = conn.execute("SELECT COUNT(*) FROM serp_results WHERE store_id='S03'").fetchone()[0]
    gt_s07_rows = conn.execute("SELECT COUNT(*) FROM serp_results WHERE store_id='S07'").fetchone()[0]
    conn.close()

    assert gt_latest_day == "2026-11-14"
    assert gt_pune_matcha_empty == 70
    assert gt_s03_rows == gt_s07_rows == 3388

    eval_cases = [
        (
            "How did we do on protein bar this week?",
            lambda q, outputs=None: (
                [("get_keyword_performance", {"keyword": "protein bar"}), ("get_competitor_shifts", {"keyword": "protein bar"})]
                if outputs is None
                else (
                    f"Protein bar recent Top-8 Organic SOV is {outputs['get_keyword_performance']['keywords'][0]['recent']['organic_sov_pct']}% "
                    f"({outputs['get_keyword_performance']['keywords'][0]['organic_sov_delta_pp']:+.2f} pp vs baseline) "
                    f"and Sponsored SOV is {outputs['get_keyword_performance']['keywords'][0]['recent']['sponsored_sov_pct']}%. "
                    f"Top competitor gain: {outputs['get_competitor_shifts']['findings'][0]['competitor']} "
                    f"({outputs['get_competitor_shifts']['findings'][0]['competitor_total_sov_delta_pp']:+.2f} pp in {outputs['get_competitor_shifts']['findings'][0]['city']})."
                )
            ),
            lambda res: (
                res["evidence"][0]["tool"] == "get_keyword_performance"
                and res["grounding_check"]["unmatched_numbers"] == []
                and "Brawn" in res["answer"]
            ),
        ),
        (
            "Why did we lose ground in Bengaluru?",
            lambda q, outputs=None: (
                [("get_oos_stock_alerts", {"city": "Bengaluru"}), ("get_competitor_shifts", {"city": "Bengaluru"})]
                if outputs is None
                else (
                    f"Stock first: {outputs['get_oos_stock_alerts']['alerts'][0]['title']} was OOS in "
                    f"{outputs['get_oos_stock_alerts']['alerts'][0]['store_name']} for {outputs['get_oos_stock_alerts']['alerts'][0]['oos_days']} days. "
                    f"Competition: {outputs['get_competitor_shifts']['findings'][0]['competitor']} gained "
                    f"{outputs['get_competitor_shifts']['findings'][0]['competitor_total_sov_delta_pp']} pp in Bengaluru since "
                    f"{outputs['get_competitor_shifts']['findings'][0]['started_from_day']}."
                )
            ),
            lambda res: (
                str(gt_p001_oos_s04) in res["answer"]
                and "Whitefield" in res["answer"]
                and "Brawn" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "Can we trust November 9 data?",
            lambda q, outputs=None: (
                [("get_trust_report", {})]
                if outputs is None
                else (
                    f"Top-8 (Page 1) on 2026-11-09 is {outputs['get_trust_report']['coverage']['top8_coverage_pct']}% valid, "
                    f"while Full-SERP coverage is {outputs['get_trust_report']['coverage']['full_serp_coverage_pct']}% because "
                    f"{outputs['get_trust_report']['coverage']['partial_page1_valid_slices']} slices failed Pages 2-3 with http_502."
                )
            ),
            lambda res: (
                "100.0%" in res["answer"]
                and "97.02%" in res["answer"]
                and "55" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "Is anything out of stock that shouldn't be?",
            lambda q, outputs=None: (
                [("get_oos_stock_alerts", {})]
                if outputs is None
                else (
                    f"Overall Peakfuel in-stock is {outputs['get_oos_stock_alerts']['overall_in_stock_pct']}%. "
                    f"Top alert: {outputs['get_oos_stock_alerts']['alerts'][0]['title']} in {outputs['get_oos_stock_alerts']['alerts'][0]['store_id']}."
                )
            ),
            lambda res: (
                "S04" in res["answer"]
                and "Peakfuel Chocolate Protein Bar Small" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "Who took our slots in Bengaluru and since when?",
            lambda q, outputs=None: (
                [("get_competitor_shifts", {"city": "Bengaluru"})]
                if outputs is None
                else (
                    f"{outputs['get_competitor_shifts']['findings'][0]['competitor']} gained "
                    f"{outputs['get_competitor_shifts']['findings'][0]['competitor_total_sov_delta_pp']} pp on "
                    f"{outputs['get_competitor_shifts']['findings'][0]['keyword']} since "
                    f"{outputs['get_competitor_shifts']['findings'][0]['started_from_day']}."
                )
            ),
            lambda res: (
                "Brawn" in res["answer"]
                and "2026-11-11" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "How does Pune compare to Bengaluru?",
            lambda q, outputs=None: (
                [("get_store_and_city_performance", {})]
                if outputs is None
                else (
                    f"{outputs['get_store_and_city_performance']['cities'][0]['city']} recent Org SOV is "
                    f"{outputs['get_store_and_city_performance']['cities'][0]['recent']['organic_sov_pct']}% "
                    f"({outputs['get_store_and_city_performance']['cities'][0]['organic_sov_delta_pp']:+.2f} pp), while "
                    f"{outputs['get_store_and_city_performance']['cities'][1]['city']} recent Org SOV is "
                    f"{outputs['get_store_and_city_performance']['cities'][1]['recent']['organic_sov_pct']}%."
                )
            ),
            lambda res: (
                "Bengaluru" in res["answer"]
                and "Pune" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "Why does matcha powder show 0 in Pune?",
            lambda q, outputs=None: (
                [("get_trust_report", {}), ("get_serp_drilldown", {"keyword": "matcha powder", "city": "Pune"})]
                if outputs is None
                else (
                    f"Pune matcha powder has {outputs['get_trust_report']['legitimate_empty_slices'][0]['slice_count']} "
                    f"legitimate empty slices (expected_total=0 across S08-S12), not a crawl failure."
                )
            ),
            lambda res: (
                str(gt_pune_matcha_empty) in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "Are Indiranagar and Indiranagar 100ft Rd separate stores?",
            lambda q, outputs=None: (
                [("get_store_and_city_performance", {})]
                if outputs is None
                else (
                    f"No: {outputs['get_store_and_city_performance']['duplicate_aliases'][0]['alias_store_id']} is a duplicate alias of "
                    f"{outputs['get_store_and_city_performance']['duplicate_aliases'][0]['canonical_store_id']} with "
                    f"{outputs['get_store_and_city_performance']['duplicate_aliases'][0]['matching_serp_rows']} identical rows and is excluded."
                )
            ),
            lambda res: (
                "S07" in res["answer"]
                and "S03" in res["answer"]
                and "3388" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "What is our Sponsored vs Organic Top-8 SOV on the latest day?",
            lambda q, outputs=None: (
                [("get_morning_summary", {})]
                if outputs is None
                else (
                    f"On {outputs['get_morning_summary']['latest_day']}, Organic Top-8 SOV is "
                    f"{outputs['get_morning_summary']['kpis']['latest']['organic_sov_pct']}% and Sponsored Top-8 SOV is "
                    f"{outputs['get_morning_summary']['kpis']['latest']['sponsored_sov_pct']}%."
                )
            ),
            lambda res: (
                "24.53%" in res["answer"]
                and "1.56%" in res["answer"]
                and "2026-11-14" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
        (
            "Show top 5 results in Whitefield for protein bar on 2026-11-14.",
            lambda q, outputs=None: (
                [(
                    "run_read_only_sql",
                    {
                        "sql": (
                            "SELECT position, brand, title, price, in_stock, sponsored "
                            "FROM serp_results "
                            "WHERE store_id='S04' AND keyword='protein bar' AND day='2026-11-14' AND position <= 5 "
                            "ORDER BY position ASC"
                        )
                    },
                )]
                if outputs is None
                else (
                    f"Returned {outputs['run_read_only_sql']['row_count']} rows for S04 protein bar on 2026-11-14; "
                    f"position 1 is {outputs['run_read_only_sql']['rows'][0]['brand']} ({outputs['run_read_only_sql']['rows'][0]['title']})."
                )
            ),
            lambda res: (
                res["evidence"][0]["tool"] == "run_read_only_sql"
                and "2026-11-14" in res["answer"]
                and res["grounding_check"]["unmatched_numbers"] == []
            ),
        ),
    ]

    assert len(eval_cases) == 10
    for question, plan_fn, assertion_fn in eval_cases:
        res = ask_question(
            question,
            db_path=REAL_DB,
            runner=_DeterministicEvalRunner(plan_fn),
        )
        assert res["trust_warnings"], f"Missing trust_warnings for: {question}"
        assert res["grounding_check"]["tools_executed"] >= 1
        assert assertion_fn(res), f"Eval failed for question: {question} -> {res}"


@pytest.mark.skipif(not REAL_DB.exists(), reason="Real crawled quickshelf.db not present")
def test_api_ask_endpoint_handles_missing_key_and_valid_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PART2_DB_PATH", str(REAL_DB))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")

    client = TestClient(app)

    # Empty question -> 400
    r_empty = client.post("/api/ask", json={"question": "   "})
    assert r_empty.status_code == 400

    # Missing API key -> graceful 503
    r_nokey = client.post("/api/ask", json={"question": "How did we do on protein bar?"})
    assert r_nokey.status_code == 503
    assert "GEMINI_API_KEY" in r_nokey.json()["detail"]

    # Mocked ask_question -> 200 contract with answer, evidence, trust_warnings
    def _fake_ask(q: str, **kwargs: Any) -> dict[str, Any]:
        return ask_question(
            q,
            db_path=REAL_DB,
            runner=_DeterministicEvalRunner(
                lambda _q, outputs=None: (
                    [("get_morning_summary", {})]
                    if outputs is None
                    else f"Latest Organic SOV is {outputs['get_morning_summary']['kpis']['latest']['organic_sov_pct']}%."
                )
            ),
        )

    monkeypatch.setattr("app.main.ask_question", _fake_ask)
    r_ok = client.post("/api/ask", json={"question": "How did we do today?"})
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert "answer" in body and "24.53%" in body["answer"]
    assert "evidence" in body and len(body["evidence"]) == 1
    assert "trust_warnings" in body and len(body["trust_warnings"]) >= 2


@pytest.mark.skipif(not REAL_DB.exists(), reason="Real crawled quickshelf.db not present")
def test_casual_conversational_routing_and_prompt_behavior(monkeypatch: pytest.MonkeyPatch) -> None:
    for msg in [
        "Hi",
        "Hello!",
        "Hey there",
        "Good morning",
        "How are you?",
        "Thanks!",
        "Thank you",
        "What can you do?",
        "Help",
    ]:
        assert is_casual_conversational(msg) is True, f"Expected casual: {msg}"

    for data_msg in [
        "Hi, how did we do on protein bar?",
        "Good morning, what happened in Bengaluru?",
        "Can we trust November 9 data?",
        "Show top 5 results in Whitefield",
        "Why is matcha powder 0 in Pune?",
    ]:
        assert is_casual_conversational(data_msg) is False, f"Expected data query: {data_msg}"

    # Conversational turn with 0 tools executed returns no report/trust-warning dump
    greeting_res = ask_question(
        "Hello",
        db_path=REAL_DB,
        runner=_DeterministicEvalRunner(
            lambda _q, outputs=None: (
                []
                if outputs is None
                else "Hi! I'm PeakFuel's QuickShelf assistant. Ask me about protein bar SOV, Bengaluru stockouts, or November 9 data trust."
            )
        ),
    )
    assert greeting_res["evidence"] == []
    assert greeting_res["grounding_check"]["tools_executed"] == 0
    assert greeting_res["trust_warnings"] == []

    # Verify GeminiAskBoxRunner disables tools on pure greetings and keeps AUTO + trust context on data queries
    import google.generativeai as genai

    captured_calls: list[dict[str, Any]] = []

    class _FakePart:
        def __init__(self, text: str) -> None:
            self.text = text
            self.function_call = None

    class _FakeCandidate:
        def __init__(self, text: str) -> None:
            self.content = type("_Content", (), {"parts": [_FakePart(text)]})()

    class _FakeResp:
        def __init__(self, text: str) -> None:
            self.candidates = [_FakeCandidate(text)]

    class _FakeChat:
        def send_message(self, content: Any, **kwargs: Any) -> _FakeResp:
            captured_calls.append({"content": content, "kwargs": kwargs})
            return _FakeResp("Hi! Ask me about PeakFuel SOV, OOS alerts, or competitor shifts.")

    class _FakeModel:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

        def start_chat(self, **kwargs: Any) -> _FakeChat:
            return _FakeChat()

    monkeypatch.setattr(genai, "configure", lambda **_kwargs: None)
    monkeypatch.setattr(genai, "GenerativeModel", _FakeModel)

    conn = connect_db(REAL_DB, read_only=True)
    try:
        reg = ToolRegistry(conn, REAL_DB)
        runner = GeminiAskBoxRunner(api_key="dummy-key", model_name="gemini-3-flash-preview")
        runner.run("Hi", reg, ["Trust warning X"])
        runner.run("How did we do on protein bar?", reg, ["Trust warning X"])
    finally:
        conn.close()

    assert len(captured_calls) == 2
    tc_greeting = captured_calls[0]["kwargs"].get("tool_config")
    assert tc_greeting is not None
    assert tc_greeting.function_calling_config.mode == genai.protos.FunctionCallingConfig.Mode.NONE
    assert "Trust warning X" not in captured_calls[0]["content"]

    assert "tool_config" not in captured_calls[1]["kwargs"]
    assert "Trust warning X" in captured_calls[1]["content"]


@pytest.mark.skipif(not REAL_DB.exists(), reason="Real crawled quickshelf.db not present")
def test_multiturn_history_forwarding_and_confirmation_keeps_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Standalone 'ok' is casual without history, but confirmations with history keep tools enabled
    assert is_casual_conversational("ok", has_history=False) is True
    for reply in ["yes", "ok", "sure", "go ahead"]:
        assert is_casual_conversational(reply, has_history=True) is False, (
            f"Expected tools enabled for follow-up confirmation '{reply}'"
        )

    import google.generativeai as genai

    captured_chats: list[dict[str, Any]] = []

    class _FakePart:
        def __init__(self, text: str) -> None:
            self.text = text
            self.function_call = None

    class _FakeCandidate:
        def __init__(self, text: str) -> None:
            self.content = type("_Content", (), {"parts": [_FakePart(text)]})()

    class _FakeResp:
        def __init__(self, text: str) -> None:
            self.candidates = [_FakeCandidate(text)]

    class _FakeChat:
        def send_message(self, content: Any, **kwargs: Any) -> _FakeResp:
            captured_chats[-1]["send"] = {"content": content, "kwargs": kwargs}
            return _FakeResp("Whitefield (S04) lost slots to Brawn after P001 OOS.")

    class _FakeModel:
        def __init__(self, **kwargs: Any) -> None:
            self.kwargs = kwargs

        def start_chat(self, **kwargs: Any) -> _FakeChat:
            captured_chats.append({"start_history": kwargs.get("history"), "send": None})
            return _FakeChat()

    monkeypatch.setattr(genai, "configure", lambda **_kwargs: None)
    monkeypatch.setattr(genai, "GenerativeModel", _FakeModel)

    sample_history = [
        {"role": "user", "content": "How did we do on protein bar this week?"},
        {
            "role": "assistant",
            "content": "Organic SOV fell to 26.79%. Would you like me to check which stores lost ground to Brawn?",
        },
    ]

    conn = connect_db(REAL_DB, read_only=True)
    try:
        reg = ToolRegistry(conn, REAL_DB)
        runner = GeminiAskBoxRunner(api_key="dummy-key", model_name="gemini-3-flash-preview")
        runner.run("yes", reg, ["Trust warning Y"], history=sample_history)
    finally:
        conn.close()

    assert len(captured_chats) == 1
    seeded = captured_chats[0]["start_history"]
    assert seeded == [
        {"role": "user", "parts": ["How did we do on protein bar this week?"]},
        {
            "role": "model",
            "parts": [
                "Organic SOV fell to 26.79%. Would you like me to check which stores lost ground to Brawn?"
            ],
        },
    ]
    send_meta = captured_chats[0]["send"]
    assert "tool_config" not in send_meta["kwargs"]
    assert "Trust warning Y" in send_meta["content"]

    # Verify POST /api/ask forwards history into ask_question and stays backwards-compatible when omitted
    forwarded: list[dict[str, Any]] = []

    def _spy_ask(q: str, **kwargs: Any) -> dict[str, Any]:
        forwarded.append({"question": q, "history": kwargs.get("history")})
        return ask_question(
            q,
            db_path=REAL_DB,
            history=kwargs.get("history"),
            runner=_DeterministicEvalRunner(
                lambda _q, outputs=None: (
                    [("get_oos_stock_alerts", {"keyword": "protein bar"})]
                    if outputs is None
                    else f"Alert store: {outputs['get_oos_stock_alerts']['alerts'][0]['store_id']}."
                )
            ),
        )

    monkeypatch.setenv("PART2_DB_PATH", str(REAL_DB))
    monkeypatch.setattr("app.main.ask_question", _spy_ask)
    client = TestClient(app)

    r_with_history = client.post("/api/ask", json={"question": "yes", "history": sample_history})
    assert r_with_history.status_code == 200
    assert forwarded[0]["question"] == "yes"
    assert forwarded[0]["history"] == sample_history

    r_no_history = client.post("/api/ask", json={"question": "Any OOS?"})
    assert r_no_history.status_code == 200
    assert forwarded[1]["history"] == []


@pytest.mark.skipif(
    not (REAL_DB.exists() and _has_live_gemini_key()),
    reason="Requires live GEMINI_API_KEY/GOOGLE_API_KEY/LLM_API_KEY and quickshelf.db",
)
def test_live_gemini_askbox_eval() -> None:
    settings = get_settings()

    # Casual greeting and non-data off-topic prompt should NOT call analytics tools or dump daily report
    for non_data in ["Hi", "Hello", "Tell me a joke"]:
        res = ask_question(
            non_data,
            db_path=REAL_DB,
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
        )
        assert res["grounding_check"]["tools_executed"] == 0, (
            f"Expected 0 tool calls for '{non_data}', got {res['evidence']}"
        )
        assert res["evidence"] == []
        assert res["trust_warnings"] == []
        assert "24.53%" not in res["answer"] and "0.9461" not in res["answer"]
        assert "?" in res["answer"], f"Expected suggested example questions for '{non_data}': {res['answer']}"

    live_cases = [
        ("How did we do on protein bar this week?", ["protein bar", "brawn"]),
        ("Why did we lose ground in Bengaluru?", ["whitefield", "brawn"]),
        ("Can we trust November 9 data?", ["502", "top-8"]),
    ]
    for question, expected_terms in live_cases:
        res = ask_question(
            question,
            db_path=REAL_DB,
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
        )
        assert res["grounding_check"]["tools_executed"] >= 1
        assert res["trust_warnings"]
        lowered = res["answer"].lower()
        for term in expected_terms:
            assert term in lowered, f"Live Gemini missed '{term}' for '{question}': {res['answer']}"

    # Multi-turn follow-up confirmation ("yes") must use seeded history + tools
    followup_res = ask_question(
        "yes",
        db_path=REAL_DB,
        api_key=settings.gemini_api_key,
        model_name=settings.gemini_model,
        history=[
            {"role": "user", "content": "How did we do on protein bar this week?"},
            {
                "role": "assistant",
                "content": (
                    "Organic Top-8 SOV on protein bar fell to 26.79%. "
                    "Would you like me to look into which specific stores lost the most ground to Brawn?"
                ),
            },
        ],
    )
    assert followup_res["grounding_check"]["tools_executed"] >= 1
    assert followup_res["trust_warnings"]
    assert any(tok in followup_res["answer"].lower() for tok in ("whitefield", "jayanagar", "s04", "s05", "brawn"))
