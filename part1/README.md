# part 1: zepto direct-api crawler (amul + full bengaluru serps)

## setup
1. open `https://www.zepto.com` in chrome, open devtools (`f12` -> network -> fetch/xhr), set delivery location to koramangala 5th block (560095), and search `protein bar`.
2. copy the `Cookie` request header from any `bff-gateway.zepto.com` call and put it in `.env` as `ZEPTO_COOKIE="..."` (standard har exports strip cookies, so cold requests hit cloudfront aws waf `202`).
3. optionally save the `.har` into `part1/captures/` if re-running `discover`.

## commands
```powershell
python -m part1.crawl discover
python -m part1.crawl crawl
python -m part1.crawl parse
python -m part1.crawl verify
```

outputs are saved to `part1/raw/` (raw json responses), `part1/output/zepto_serps.csv` (873 rows across 30/30 queries), and `part1/output/amul_slice.csv` (68 amul rows). see `part1/WRITEUP.md` for the half-page summary.
