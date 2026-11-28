"""Endpoint and session discovery from browser DevTools HAR exports."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from .config import CAPTURES_DIR, DISCOVERED_PATH, PART1_DIR

SESSION_PATH = PART1_DIR / "session.json"

ENDPOINT_PATTERNS: dict[str, tuple[str, ...]] = {
    "search": ("search", "user-search-service", "query"),
    "store_resolution": ("store", "serviceability", "layout", "location", "address", "eta"),
    "geocode": ("place", "geocode", "autocomplete", "maps", "lat"),
    "product_detail": ("product", "pdp", "inventory", "sku"),
}

SENSITIVE_HEADER_KEYS = {
    "cookie",
    "authorization",
    "x-csrf-secret",
    "x-xsrf-token",
    "request-signature",
}

PSEUDO_OR_HOP_HEADERS = {
    "host",
    "content-length",
    "connection",
    "accept-encoding",
}


@dataclass
class CapturedCall:
    category: str
    method: str
    url: str
    host: str
    path: str
    status: int
    query_params: dict[str, list[str]]
    headers: dict[str, str]
    request_body: Any
    response_sample: Any


def _classify_url(url: str) -> str:
    lowered = url.lower()
    for category, tokens in ENDPOINT_PATTERNS.items():
        if any(tok in lowered for tok in tokens):
            return category
    return "other"


def _is_zepto_api_entry(entry: dict[str, Any]) -> bool:
    req = entry.get("request", {})
    url = req.get("url", "")
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if "zepto" not in host:
        return False
    mime = entry.get("response", {}).get("content", {}).get("mimeType", "").lower()
    resource_type = str(entry.get("_resourceType", "")).lower()
    if resource_type in {"xhr", "fetch"}:
        return True
    return "json" in mime or "/api/" in parsed.path.lower()


def _parse_json_safe(raw: str | None) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw[:500]


def _extract_headers(header_list: list[dict[str, str]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in header_list:
        name = item.get("name", "")
        if not name or name.startswith(":"):
            continue
        if name.lower() in PSEUDO_OR_HOP_HEADERS:
            continue
        out[name] = item.get("value", "")
    return out


def _extract_cookies(entry: dict[str, Any], headers: dict[str, str]) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for c in entry.get("request", {}).get("cookies", []):
        if c.get("name"):
            cookies[c["name"]] = c.get("value", "")
    if not cookies:
        for k, v in headers.items():
            if k.lower() == "cookie":
                for part in v.split(";"):
                    if "=" in part:
                        ck, cv = part.strip().split("=", 1)
                        cookies[ck] = cv
    return cookies


def find_latest_har(captures_dir: Path = CAPTURES_DIR) -> Path | None:
    if not captures_dir.exists():
        return None
    hars = sorted(captures_dir.glob("*.har"), key=lambda p: p.stat().st_mtime, reverse=True)
    return hars[0] if hars else None


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    redacted: dict[str, str] = {}
    for k, v in headers.items():
        if k.lower() in SENSITIVE_HEADER_KEYS:
            redacted[k] = f"<redacted len={len(v)}>"
        else:
            redacted[k] = v
    return redacted


def discover_from_har(har_path: Path) -> dict[str, Any]:
    """Inspect a Chrome DevTools HAR capture and persist endpoint + session templates."""
    data = json.loads(har_path.read_text(encoding="utf-8"))
    entries = data.get("log", {}).get("entries", [])

    calls: list[CapturedCall] = []
    merged_cookies: dict[str, str] = {}
    latest_headers_by_cat: dict[str, dict[str, str]] = {}

    for entry in entries:
        if not _is_zepto_api_entry(entry):
            continue
        req = entry["request"]
        resp = entry.get("response", {})
        url = req["url"]
        parsed = urlparse(url)
        headers = _extract_headers(req.get("headers", []))
        merged_cookies.update(_extract_cookies(entry, headers))

        post_text = req.get("postData", {}).get("text")
        resp_text = resp.get("content", {}).get("text")
        cat = _classify_url(url)

        calls.append(
            CapturedCall(
                category=cat,
                method=req.get("method", "GET"),
                url=url,
                host=parsed.netloc,
                path=parsed.path,
                status=int(resp.get("status", 0)),
                query_params=parse_qs(parsed.query),
                headers=headers,
                request_body=_parse_json_safe(post_text),
                response_sample=_parse_json_safe(resp_text),
            )
        )
        latest_headers_by_cat[cat] = headers

    security_signals = sorted(
        {
            k.lower()
            for c in calls
            for k in c.headers
            if any(tok in k.lower() for tok in ("csrf", "xsrf", "signature", "auth", "token", "device", "session", "store"))
        }
    )

    session_payload = {
        "source_har": str(har_path.name),
        "cookies": merged_cookies,
        "has_aws_waf_token": "aws-waf-token" in merged_cookies,
        "headers_by_category": latest_headers_by_cat,
    }
    SESSION_PATH.write_text(json.dumps(session_payload, indent=2), encoding="utf-8")

    discovered = {
        "source_har": str(har_path.name),
        "total_zepto_api_calls": len(calls),
        "cookie_keys": sorted(merged_cookies.keys()),
        "has_aws_waf_token": "aws-waf-token" in merged_cookies,
        "security_header_keys": security_signals,
        "endpoints": [
            {
                "category": c.category,
                "method": c.method,
                "url": c.url,
                "status": c.status,
                "query_params": c.query_params,
                "headers_redacted": redact_headers(c.headers),
                "request_body": c.request_body,
                "response_top_keys": list(c.response_sample.keys())
                if isinstance(c.response_sample, dict)
                else type(c.response_sample).__name__,
            }
            for c in calls
        ],
    }
    DISCOVERED_PATH.write_text(json.dumps(discovered, indent=2), encoding="utf-8")
    return discovered
