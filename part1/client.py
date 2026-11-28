"""Direct HTTP/2 client for Zepto API endpoints with backoff and raw response saving."""

from __future__ import annotations

import json
import os
import random
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .config import PART1_DIR, RAW_DIR
from .discovery import SESSION_PATH

ROOT_ENV_PATH = PART1_DIR.parent / ".env"


class WafChallengeError(RuntimeError):
    """Raised when CloudFront/AWS WAF returns a 202 challenge instead of API data."""


class SessionExpiredError(RuntimeError):
    """Raised when Zepto rejects the session/signature (401/403)."""


class RateLimitError(RuntimeError):
    """Raised when an endpoint returns persistent HTTP 429 rate-limiting."""


@dataclass
class RetryConfig:
    max_attempts: int = 5
    base_delay_s: float = 1.0
    max_delay_s: float = 30.0
    min_interval_s: float = 0.7


def load_dotenv(env_path: Path = ROOT_ENV_PATH) -> None:
    """Minimal .env loader (avoids extra dependencies)."""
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


def _load_session_file(path: Path = SESSION_PATH) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"cookies": {}, "headers_by_category": {}}


def _cookie_dict(session_data: dict[str, Any]) -> dict[str, str]:
    cookies = dict(session_data.get("cookies", {}))
    env_cookie = os.getenv("ZEPTO_COOKIE", "").strip()
    if env_cookie:
        for part in env_cookie.split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                cookies[k] = v
    return cookies


class ZeptoDirectClient:
    """Thin, resilient httpx client that persists raw JSON responses before parsing."""

    def __init__(
        self,
        raw_dir: Path = RAW_DIR,
        retry: RetryConfig | None = None,
        timeout_s: float = 15.0,
    ) -> None:
        load_dotenv()
        self.raw_dir = raw_dir
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.retry = retry or RetryConfig()
        self._last_req_ts = 0.0

        session_data = _load_session_file()
        self.headers_by_category: dict[str, dict[str, str]] = session_data.get(
            "headers_by_category", {}
        )
        cookies = _cookie_dict(session_data)

        default_headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/plain, */*",
            "Origin": "https://www.zepto.com",
            "Referer": "https://www.zepto.com/",
        }
        self._client = httpx.Client(
            http2=True,
            timeout=timeout_s,
            headers=default_headers,
            cookies=cookies,
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "ZeptoDirectClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _pace(self) -> None:
        elapsed = time.monotonic() - self._last_req_ts
        if elapsed < self.retry.min_interval_s:
            time.sleep(self.retry.min_interval_s - elapsed)
        self._last_req_ts = time.monotonic()

    def _merged_headers(
        self, category: str, extra_headers: dict[str, str] | None = None
    ) -> dict[str, str]:
        headers = {
            k: v
            for k, v in self.headers_by_category.get(category, {}).items()
            if k.lower() not in {"cookie", "host", "content-length", "accept-encoding"}
        }
        req_id = str(uuid.uuid4())
        headers["request_id"] = req_id
        headers["requestid"] = req_id

        if os.getenv("ZEPTO_AUTH_TOKEN"):
            headers["authorization"] = f"Bearer {os.environ['ZEPTO_AUTH_TOKEN']}"
        if os.getenv("ZEPTO_CSRF_SECRET"):
            headers["x-csrf-secret"] = os.environ["ZEPTO_CSRF_SECRET"]
        if os.getenv("ZEPTO_XSRF_TOKEN"):
            headers["x-xsrf-token"] = os.environ["ZEPTO_XSRF_TOKEN"]
        if extra_headers:
            headers.update(extra_headers)
        return headers

    def request_json(
        self,
        method: str,
        url: str,
        *,
        category: str = "other",
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
        save_name: str | None = None,
        meta: dict[str, Any] | None = None,
        max_attempts: int | None = None,
    ) -> dict[str, Any]:
        headers = self._merged_headers(category, extra_headers)
        attempts = max_attempts or self.retry.max_attempts
        last_exc: Exception | None = None

        for attempt in range(1, attempts + 1):
            self._pace()
            try:
                resp = self._client.request(
                    method, url, params=params, json=json_body, headers=headers
                )
            except httpx.RequestError as exc:
                last_exc = exc
                self._backoff(attempt)
                continue

            if resp.status_code == 202 and resp.headers.get("x-amzn-waf-action") == "challenge":
                raise WafChallengeError(
                    "CloudFront AWS WAF returned 202 challenge (missing/expired aws-waf-token cookie). "
                    "Set ZEPTO_COOKIE in .env or export HAR with 'Allow to generate HAR with sensitive data'."
                )
            if resp.status_code in (401, 403):
                raise SessionExpiredError(
                    f"HTTP {resp.status_code} from {url}: check session cookies, CSRF, or request-signature."
                )
            if resp.status_code == 429:
                last_exc = RateLimitError(f"HTTP 429 rate limited on {url}")
                if "Retry-After" in resp.headers:
                    retry_after = float(resp.headers["Retry-After"])
                    time.sleep(min(retry_after, self.retry.max_delay_s))
                else:
                    self._backoff(attempt)
                continue
            if resp.status_code >= 500:
                last_exc = RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                self._backoff(attempt)
                continue

            resp.raise_for_status()
            payload = resp.json()
            if save_name:
                self._save_raw(save_name, url, params, json_body, payload, meta)
            return payload

        if isinstance(last_exc, RateLimitError):
            raise last_exc
        raise RuntimeError(f"Failed after {attempts} attempts: {url}") from last_exc

    def _backoff(self, attempt: int) -> None:
        delay = min(self.retry.base_delay_s * (2 ** (attempt - 1)), self.retry.max_delay_s)
        jitter = random.uniform(0, 0.4 * delay)
        time.sleep(delay + jitter)

    def _save_raw(
        self,
        save_name: str,
        url: str,
        params: dict[str, Any] | None,
        json_body: dict[str, Any] | None,
        payload: Any,
        meta: dict[str, Any] | None = None,
    ) -> Path:
        out_path = self.raw_dir / f"{save_name}.json"
        envelope = {
            "crawled_at": datetime.now(timezone.utc).isoformat(),
            "meta": meta or {},
            "request": {"url": url, "params": params, "body": json_body},
            "response": payload,
        }
        out_path.write_text(json.dumps(envelope, indent=2, ensure_ascii=False), encoding="utf-8")
        return out_path
