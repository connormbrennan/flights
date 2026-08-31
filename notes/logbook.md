# Logbook

Use this as a running research log.

A good entry records:
- what you did
- why you did it
- what changed
- what the result means
- what the next step is

---

## YYYY-MM-DD

### Task
-

### What I did
-

### Result
-

### Interpretation
-

### Next step
-

## 2026-08-31

### Task
- Estimate day-of-week airline pricing.

### What I did
- Created a production task that collects matched Monday--Sunday nonstop fare profiles 56--62 days ahead, stores same-day reruns with deterministic deduplication, and estimates departure-day effects at both the daily-minimum and carrier-average levels.

### Result
- The non-parametric estimator requires complete seven-day route-carrier-week-purchase-date cells; the regression uses route × carrier × target-week fixed effects, controls for lead days, and clusters by target week by default.

### Interpretation
- Demeaning within purchase date avoids comparing departure weekdays quoted on different observation dates. Purchase-day effects remain descriptive until enough repeated target weeks accumulate.

### Next step
- Switched primary collection from Playwright to `fast-flights` 3.1 and updated the `flights` Conda environment. Run `python cli.py --test` and begin daily collection only after checking the returned airline, time, duration, and price fields.

### Route sample and storage update
- Added a source-data task for the 400 largest 2025 Q4 contiguous-state city-pair markets in DOT Consumer Airfare Report Table 1, ranked by passengers per day. Each directionless city market is represented by its highest-passenger Table 1a airport pair when available (331 routes) or principal endpoint airports otherwise (69 routes); collection follows the report's stored city order rather than duplicating reverse directions.
- Replaced the persistent DuckDB file with one Zstandard-compressed Parquet partition per UTC scrape date. DuckDB remains the in-memory query layer, same-day deduplication is preserved, and collection now pauses exactly 0.3 seconds between consecutive route-date queries.

### Full collection validation
- Ran the complete 400-route by 7-date collection on 2026-08-31. After retrying one transient ATL--ORD timeout, the daily Zstandard Parquet contains 18,420 unique fare records covering 2,739 of 2,800 route-date cells (97.82%), 394 routes, 11 carriers, fares from $34 to $1,285, and lead times from 56 to 62 days.
- Confirmed that the repeated PBI/MSP `IndexError` cases are Google responses with no flight payload that `fast-flights` 3.1 indexes incorrectly. Added a narrow guard so these become ordinary missing route-dates without redundant retries; the full suite now passes 16 tests.
