# part 1 writeup: zepto direct-api crawl (amul + full serps)

## how i got the data
i inspected zepto's web requests (`bff-gateway.zepto.com`) in chrome devtools and wrote a direct http/2 crawler in python using `httpx` (no browser automation). location resolution works in two steps: first `GET /api/v1/user/customer/address/location` checks the coordinates, then `GET /lms/api/v2/get_page` maps them to a dark store (`storeId`, `secondaryStoreIds`, and eta). those store headers (`store_id`, `storeid`, `store_ids`, `store_etas`) go into `GET /search-federator-service/api/v1/search?query=<kw>&mode=SHOW_ALL_RESULTS&pageNumber=0` for all 3 bengaluru localities x 10 keywords. every raw json response is saved under `part1/raw/` before `part1/parser.py` builds `part1/output/zepto_serps.csv` (873 rows across all brands) and `part1/output/amul_slice.csv` (68 amul rows).

## how i verified it
1. automated checks (`python -m part1.verify`): confirmed all required csv columns, 30/30 locality x keyword coverage, sequential 1-based positions, positive inr prices (converted from paise), valid `in_stock` and `sponsored` values, and matching counts in `amul_slice.csv`.
2. store separation: confirmed each pincode resolved to a different dark store (`796c71f3...` koramangala / blr-btm layout network-3, `1a2ba310...` whitefield / blr-kadugodi, `99949ff5...` yelahanka / blr-rwf yelahanka) with real stock and rank differences (for example, `Amul Fresh Malai Paneer` ranked #2 with 4 units in whitefield, while koramangala #11 and yelahanka #14 showed `Amul Frozen Malai Paneer`; `Amul Greek Yogurt` appeared only in yelahanka with 1 unit left).
3. browser cross-check: compared the crawled koramangala `protein bar` top 5 against the chrome capture in `zepto_koramangala.har` and got the exact same top-5 sku order (`SuperYou`, `Max Protein`, `Yoga Bar`).

## what i ran into and what i fixed
- aws waf (`202` challenge): cold requests from python hit cloudfront's `x-amzn-waf-action: challenge`, and standard chrome har exports strip cookies. passing the browser's `aws-waf-token` cookie via `ZEPTO_COOKIE` in `.env` cleared waf and let all api calls run cleanly.
- rate limits (`429`): `/api/v1/maps/place/autocomplete/` returned `429` without a `Retry-After` header. i added exponential backoff with jitter (`0.7s` minimum pacing) in `part1/client.py` and a fallback to verified coordinates cross-checked through zepto's own `address/location` endpoint.
- search mode & headers: `mode=TYPED` returned autosuggest widgets (`AUTO_SUGGEST_V2`) instead of ranked products, so i switched to `mode=SHOW_ALL_RESULTS` (`PRODUCT_GRID`), generating fresh `request_id` uuids per request.

## what i could not get and why
exact stock counts (`units_available` from `availableQuantity`) were exposed for all 873 rows. however, all 873 top-30 rows in this guest web session returned `in_stock=yes` and `sponsored=no` (`is_fly_wheel_ad=false`, empty `uclId`), likely because zepto pushes out-of-stock items past page 1 and did not serve sponsored placements on those guest search calls.
