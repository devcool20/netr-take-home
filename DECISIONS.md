# design decisions and trade-offs

running log of choices, trade-offs, and things i changed or overrode while building part 1 and part 2.

## part 1: zepto crawler

1. **brand choice (`Amul`) and full serp csv:**
   i picked `Amul` because it shows up across most of the 10 keywords (`paneer`, `ice cream`, `dark chocolate`, `cold coffee`, `peanut butter`, `greek yogurt`). instead of filtering only amul rows during the crawl, `zepto_serps.csv` keeps all ranked products per search (873 rows) with the `brand` column intact, and `amul_slice.csv` isolates the 68 amul rows. that keeps rank positions and competitor crowding visible without extra requests.

2. **direct http client (`httpx`) with browser cookie:**
   per the brief, i did not drive a browser to scrape. cold requests to `bff-gateway.zepto.com` return `202` from cloudfront aws waf (`x-amzn-waf-action: challenge`). instead of trying to bypass waf in code, i captured a real session cookie (`ZEPTO_COOKIE`) from chrome devtools and replayed zepto's bff endpoints directly in python.

3. **raw-first storage and snake_case columns:**
   raw json responses are saved to `part1/raw/` before parsing so parser tweaks never need a re-crawl. columns use `in_stock` and `units_available` in snake_case.

4. **live fixes during crawl:**
   - `/api/v1/maps/place/autocomplete/` threw `429` without `Retry-After`, so `part1/client.py` backs off exponentially and `part1/crawl.py` falls back to coordinates verified via `/api/v1/user/customer/address/location`.
   - `mode=TYPED` returned autosuggest cards (`AUTO_SUGGEST_V2`) instead of products, so i switched search calls to `mode=SHOW_ALL_RESULTS`.

## part 2: quickshelf end-to-end pipeline (peakfuel)

1. **storage (`sqlite` in wal mode):**
   i chose single-file sqlite with `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, and `foreign_keys=ON`. evaluators can run everything locally with zero db setup, and fastapi reads don't block while the crawler writes.
   - **known concurrency trade-off:** `part2/backend/app/crawler.py` shares one `sqlite3.Connection` across async worker tasks. this stays safe only because every db helper in `db.py` is synchronous on the single asyncio event-loop thread (no `await` inside transactions). moving db calls to threads later would require per-thread connections or a dedicated writer queue.

2. **resumable crawler (`part2/backend/app/crawler.py`):**
   - `AsyncTokenBucket` paces requests at `11.2 req/s` (under the mock's `12 req/s` bucket) with global `429 Retry-After` cooldown.
   - `concurrency=10` and `timeout=15s` prevent the slow store's 8s sleep from stalling the run.
   - validates `total` in every `200` response to catch silent empty-200 failures, detects `store_id` mismatches, and checkpoints per page in `crawl_pages` + per slice in `crawl_slices` so killing mid-run resumes cleanly with zero duplicate rows.

3. **data trust gate (`part2/backend/app/checks.py`):**
   - computes a sha-256 signature of each store's serps and catches `S07` (*Indiranagar 100ft Rd*) as an exact duplicate alias of `S03` (*Indiranagar*, identical lat/lng and 3,388 matching rows). `S07` is excluded from city and overall rollups.
   - separates **top-8 (page 1)** coverage (100.0% valid across 1,848 deduplicated slices) from **pages 2 to 3** coverage (97.02% valid, because 55 slices on `2026-11-09` returned `502` on page > 1). valid page 1 data is preserved instead of throwing away the whole day, while unmeasured pages 2 to 3 are never counted as zero.
   - keeps legitimate `total == 0` slices (70 `matcha powder` slices in pune) separate from crawler failures.

4. **metrics (`part2/backend/app/analytics.py`):**
   - **top-8 share of voice (sov %):** share of first-screen slots (positions 1 to 8), weighted by `monthly_searches` and strictly split into organic vs sponsored. unmeasured slices are excluded from denominators.
   - **top-8 dcg:** position-decay score (`1 / log2(pos + 1)` across slots 1 to 8) to catch rank drops inside the first screen that flat share-of-voice hides.
   - **stock-first attribution:** overall and top-8 in-stock % + chronic oos sku alerts come before competitor attribution.

5. **ask-box (`part2/backend/app/askbox.py`):**
   - reads `GEMINI_API_KEY` from env (with `GEMINI_MODEL` override) and uses tool-calling over 8 deterministic analytics/trust functions plus a guarded read-only `run_read_only_sql` tool (`SELECT`/`WITH` only, `mode=ro`, `PRAGMA query_only=ON`, row cap 100).
   - live probing showed `gemini-2.5-flash` returning `404` and `gemini-flash-latest` hitting `429` quota, so i configured fail-fast fallback across `gemini-3-flash-preview` and `gemini-3.1-flash-lite-preview`, with explicit `HTTPException` handling in `/api/ask` so cors headers don't break on errors.
   - every reply includes a structured `evidence` trace and a numeric `grounding_check`, with `trust_warnings` attached on data queries, backed by automated evals in `part2/backend/tests/test_askbox_eval.py`.
   - added `is_casual_conversational` + `Mode.NONE` `tool_config` for standalone greetings/small talk and updated intent routing in `SYSTEM_PROMPT` so non-data messages reply naturally in 1–2 sentences with example questions and `0` tool calls instead of dumping the morning report.
   - set `GRPC_DNS_RESOLVER=native` before importing `google.generativeai` because default Windows `c-ares` DNS intermittently failed (`WSA 11002`), while `transport="rest"` broke Gemini 3 multi-turn tool calling by stripping `thought_signature`.

6. **frontend (`part2/frontend/`):**
   - next.js app router + typescript + tailwind + recharts, built from the 4 screens in `part2/designs/`.
   - removed hardcoded mockup numbers (`Est. Daily Lost GMV`, `Gemini 1.5 Pro`, fake resupply times) and broken placeholder images, replacing them with live fastapi data and a custom svg monogram (`PeakfuelMonogram`).
   - fixed ask-box drawer corner clipping, markdown bold/list rendering, chart toggle line-wrapping, calm neutral brief metadata pills, single-line KPI header badges, and a city-switching race condition (`?city=` api filtering + request sequence guard).

7. **deployment performance & cors hardening (render + vercel):**
   - live browser profiling against vercel (`https://frontend-wheat-xi-97.vercel.app`) + render (`https://netr-take-home.onrender.com`) revealed that even when warm, 5 parallel uncached dashboard endpoints took `20.4s` on render's 0.1 vcpu free tier due to redundant sqlite scans + sha-256 checks (`5x`), plus `top-bar` flashing `"undefined Excluded"` while loading.
   - added `get_db_version_key` caching across `checks.py` and `analytics.py`, covering index `idx_serp_pos_mismatch`, `lifespan` startup cache warming (`392.5 ms` cold prewarm -> `4.77 ms` warm 5-endpoint pass locally), `GZipMiddleware`, combined `GET /api/dashboard` (with `404` fallback to legacy endpoints), fixed trailing-slash CORS origin handling, client-side city payload caching + transient retry, and a clean `"Checking coverage..."` loading state.
