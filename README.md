# netr founding engineer take-home

submission by divyanshu sharma.

- **part 1 (`part1/`)**: direct-api crawler for zepto across 3 bengaluru localities x 10 keywords (`Amul` + full serp context), raw json captures, verified csvs, and half-page writeup.
- **part 2 (`part2/`)**: end-to-end quick-commerce pipeline against `quickshelf_mock.py` for **peakfuel** (resumable crawler -> sqlite wal -> trust checks -> analytics -> fastapi -> next.js morning page + gemini ask-box + evals).

## urls:

- backend: https://netr-take-home.onrender.com/
- frontend: https://frontend-wheat-xi-97.vercel.app/

---

## repo layout

```text
.
├── part1/
│   ├── client.py, crawl.py, discovery.py, parser.py, verify.py, config.py
│   ├── raw/                  # saved raw json responses from zepto
│   ├── output/               # zepto_serps.csv (873 rows), amul_slice.csv (68 rows)
│   └── WRITEUP.md            # half-page part 1 writeup
├── part2/
│   ├── backend/
│   │   ├── app/              # db.py, crawler.py, checks.py, analytics.py, askbox.py, main.py
│   │   └── tests/            # crawler resume, checks/metrics, and ask-box eval tests
│   ├── frontend/             # next.js morning command center + ask-box + drilldowns
│   └── designs/              # stitch reference screens and design tokens
├── DECISIONS.md              # running architecture & override notes
├── .env.example              # required env vars (ZEPTO_COOKIE, GEMINI_API_KEY)
└── requirements.txt          # python dependencies for part 1 & part 2
```

---

## how to run it

### prerequisites
- python 3.11+ (3.10+ works)
- node.js 20+ and npm (for part 2 frontend)
- copy `.env.example` to `.env` and fill in `GEMINI_API_KEY` (and `ZEPTO_COOKIE` only if re-crawling live zepto):

```powershell
cp .env.example .env
pip install -r requirements.txt
```

### part 1 (zepto direct-api crawler)
the already-crawled outputs live in `part1/raw/`, `part1/output/zepto_serps.csv`, and `part1/output/amul_slice.csv`. to re-parse or verify existing outputs:

```powershell
python -m part1.crawl parse
python -m part1.crawl verify
```

to run a fresh live crawl, set `ZEPTO_COOKIE` in `.env` (copied from chrome devtools on `bff-gateway.zepto.com`) and run:

```powershell
python -m part1.crawl crawl
python -m part1.crawl parse
python -m part1.crawl verify
```

see `part1/WRITEUP.md` for the half-page explanation.

### part 2 (quickshelf end-to-end pipeline)

**1. start the mock server** (from the folder containing `quickshelf_mock.py`, or pass its path):

```powershell
python quickshelf_mock.py
```

**2. run the resumable crawler** (creates `part2/backend/data/quickshelf.db`):

```powershell
cd part2/backend
python -m app.crawler
```

*kill-and-restart test:* press `Ctrl+C` (or kill the process) partway through and run `python -m app.crawler` again. it resets stale `in_progress` slices, skips completed slices and already-saved pages, and finishes with zero duplicate rows.

**3. run the backend test & ask-box eval suite:**

```powershell
# from repo root (offline evals + integration tests + crawler resume test)
python -m pytest part2/backend/tests/ -k "not test_live_gemini_askbox_eval" -v

# full suite including live gemini tool-calling eval (needs GEMINI_API_KEY)
python -m pytest part2/backend/tests/ -v
```

**4. start the fastapi backend (`http://127.0.0.1:8000`):**

```powershell
cd part2/backend
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**5. start the next.js morning dashboard (`http://localhost:3000`):**

```powershell
cd part2/frontend
npm install
npm run dev
```

open `http://localhost:3000`.

---

## main choices and why

- **sqlite in wal mode (`part2/backend/app/db.py`):** zero external database setup so anyone reviewing the repo can run it immediately. wal lets fastapi read while the crawler writes, and per-page checkpoints in `crawl_pages` + idempotent upserts in `serp_results` make kill-and-restart safe.
  - *concurrency note:* `crawler.py` shares one `sqlite3.Connection` across async worker tasks. this is safe only while db calls remain synchronous on the single asyncio event-loop thread.
- **resumable async crawler (`part2/backend/app/crawler.py`):** uses an `AsyncTokenBucket` at `11.2 req/s` with global `429 Retry-After` backoff, `15s` timeouts + `10` concurrent workers so the slow store's 8s delay doesn't stall everything, and checks that `total` exists on every `200` response to catch silent empty failures.
- **explicit trust checks before metrics (`part2/backend/app/checks.py`):**
  - hashes each store's serps with sha-256 and catches `S07` (*Indiranagar 100ft Rd*) as an exact duplicate alias of `S03` (*Indiranagar*, 3,388 identical rows), excluding `S07` from city and overall rollups.
  - separates **top-8 (page 1)** validity (100.0%) from **pages 2 to 3** validity (97.02% due to 55 `502` errors on `2026-11-09`), so valid page 1 data isn't thrown away while unmeasured pages 2 to 3 are never reported as zero.
  - distinguishes legitimate `total == 0` slices (70 `matcha powder` searches in pune) from crawl failures.
- **domain metrics (`part2/backend/app/analytics.py`):**
  - **top-8 sov (%)** weighted by `monthly_searches` and strictly split into organic vs sponsored, excluding unmeasured slices from denominators.
  - **top-8 dcg (`1 / log2(pos + 1)`)** to surface rank slippage inside slots 1 to 8.
  - **stock-first attribution:** in-stock % and chronic oos sku alerts appear before competitor gains (`Peakfuel Chocolate Protein Bar Small` oos in `S04` whitefield and `S05` jayanagar came before `Brawn`'s bengaluru push on `2026-11-11`).
- **grounded ask-box (`part2/backend/app/askbox.py`):** instead of letting an llm guess numbers or write unguarded sql, gemini calls 8 deterministic functions from `checks.py` and `analytics.py` plus a strict read-only sql tool (`SELECT`/`WITH` only, `mode=ro`, `PRAGMA query_only=ON`). every reply attaches active `trust_warnings` (on data queries), a structured `evidence` trace, and a numeric `grounding_check`, verified by automated evals in `test_askbox_eval.py`. casual greetings/non-data messages bypass tools cleanly.
- **fast dashboard loading & caching (`part2/backend/app/main.py`, `analytics.py`, `checks.py`):** `get_db_version_key` caches trust, store/city, and city-scoped analytics in memory, `lifespan` warms all city scopes on startup, `idx_serp_pos_mismatch` indexes Page-1 lookups, `GZipMiddleware` compresses payloads, and `GET /api/dashboard` serves all 5 panels in one roundtrip (with `404` fallback, client-side city caching, and automatic `GET` retry for cold starts). supports `CORS_ORIGINS` env var alongside localhost and `*.vercel.app`.

---

## what i chose to leave out

- **automated aws waf bypass in part 1:** used a real browser-captured `ZEPTO_COOKIE` instead of fighting cloudfront challenges or automating a headless browser.
- **dashboard auth and user accounts:** built for a single brand manager opening one morning page locally.
- **background job scheduler / cron:** crawler runs via cli rather than adding celery/apscheduler complexity for a 14-day static mock.
- **invented revenue/gmv estimates:** only reported metrics actually supported by `quickshelf_mock.py` (ranks, search volume, stock, sponsored vs organic) rather than fabricating rupee losses or target benchmarks.

---

## what i would change for 40 stores x 150 keywords x 4 times a day

that is `6,000` store-keyword pairs per run (`24,000` queries/day, up to `72,000` page requests/day across 3 pages):

1. **database:** move off single-file sqlite to postgres (or timescaledb/clickhouse for historical serp rows), since 24k runs/day with concurrent workers would hit sqlite's single-writer lock.
2. **crawler & queue:** push `(store_id, keyword, run_slot, page)` jobs onto a queue (redis/sqs) with distributed worker pools, per-store rate limiters, and proxy/session rotation so one slow or rate-limited store never blocks a batch.
3. **raw archive & rollups:** store raw json payloads in object storage (s3) instead of inside the transactional db table, and pre-aggregate daily/hourly top-8 sov, dcg, and oos tables right after each `checks.py` pass so the morning page stays sub-100ms.
4. **monitoring & freshness:** alert on slack/pagerduty whenever top-8 coverage drops below threshold (e.g. >2% soft-200 or `502` failures) or a new store alias appears, and track crawl-slot timestamps so 4x/day intraday shifts don't overwrite each other.

---

## where i disagreed with / overrode the ai's code

1. **shared sqlite connection in `crawler.py`:** the crawler opens a single `sqlite3.Connection` shared across 10 async workers. i flagged this as an explicit concurrency trade-off rather than pretending it scales to threaded db calls; right now it's safe only because every helper in `db.py` is synchronous on one event-loop thread.
2. **preserving nov 9 page 1 instead of dropping partial slices:** instead of treating any `partial` slice as completely bad, i made sure `checks.py` and `analytics.py` separate top-8 coverage from pages 2 to 3 coverage and expose both explicitly on api responses, while keeping `S03`/`S07` deduplication visible.
3. **ripping out stitch mockup hallucinations:** the stitch designs invented fake numbers (`Est. Daily Lost GMV`, `Gemini 1.5 Pro`, fake resupply times, `Blinkit`) and broken image tags, and placed the floating ask-box right on top of the chart. i overrode all of that in the next.js build so 100% of data comes live from fastapi, fixed the docked ask-box spacing, and replaced broken images with a custom svg monogram.
4. **fixing live ui bugs after testing:** after running the servers, i caught and pushed fixes for ask-box drawer corner clipping, literal markdown tokens showing up in answers, loud/cluttered status badges in the 30-second brief, and a city-filter race condition where switching to pune kept showing the all-cities brief until the request finished.
5. **fixing deployed render/vercel latency (`20.4s` warm -> sub-second):** profiling the deployed site showed 5 uncached parallel endpoints thrashing render's 0.1 vcpu free tier, a trailing-slash cors origin, and an `"undefined Excluded"` loading flash. added db-versioned in-memory caching + startup warming, covering index `idx_serp_pos_mismatch`, gzip, combined `/api/dashboard`, client city caching, and clean loading states.
