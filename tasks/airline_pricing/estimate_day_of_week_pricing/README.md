# Estimate day-of-week airline pricing

This task collects a matched seven-day profile of one-way economy nonstop fares about eight weeks before departure and estimates whether some departure weekdays are systematically cheaper than others.

The task deliberately distinguishes two questions that are often conflated:

1. **What day is cheapest to fly?** Departure-day coefficients and demeaned weekly profiles answer this.
2. **What day is cheapest to buy?** The purchase-day × departure-day heatmap is descriptive evidence. A causal purchase-day claim requires repeated observations of comparable itineraries and enough target weeks; see “Interpretation limits.”

## Structure

```text
estimate_day_of_week_pricing/
├── Makefile
├── README.md
├── input/
├── output/
└── code/
    ├── Makefile
    ├── cli.py
    ├── config.py
    ├── scraper/
    │   ├── google_flights.py
    │   └── parser.py
    ├── storage/
    │   └── database.py
    ├── analysis/
    │   ├── demeaned_estimator.py
    │   ├── regression.py
    │   └── plots.py
    └── tests/
```

The route sample comes from the upstream `tasks/airline_pricing/import_bts_city_pairs` task. Carrier classifications, the pinned BTS reporting quarter, horizon choices, retry behavior, and inference choices live in `config/params.yaml` at the repository root.

## Setup

From the repository root, create and activate the declared Conda environment:

```bash
conda env create -f environment.yml
conda activate flights
```

`requirements.txt` contains the equivalent pip dependency declaration for GitHub Actions and non-Conda installations. Package installation is intentionally not part of the task Makefile. Collection uses `fast-flights` 3.x and does not require a browser. Run the unsaved single-query test before starting a daily series:

```bash
cd tasks/airline_pricing/estimate_day_of_week_pricing/code
python cli.py --test
```

`--test` queries only the first ranked BTS route and first target date, prints parsed records, and saves nothing. A successful test should return at least one record with a plausible fare, carrier, and local departure/arrival time.

## Daily collection

```bash
cd tasks/airline_pricing/estimate_day_of_week_pricing
make collect
```

If the Conda environment is not activated in the calling shell, pass its interpreter explicitly:

```bash
make PYTHON=/opt/anaconda3/envs/flights/bin/python collect
```

Or call the CLI directly from `code/`:

```bash
python cli.py --run-once
```

For a single-query test against a controlled target-week reference date:

```bash
python cli.py --test --scrape-date 2026-08-31
```

The date override is deliberately restricted to unsaved tests. Current web prices cannot be validly backdated; a saved run always records the actual UTC query date and timestamp.

On each UTC collection date, the code chooses the first Monday at least eight full weeks away and requests all seven dates in that Monday–Sunday week. Lead times are therefore 56–62 days. `fast-flights` builds the encoded Google Flights query for one-way economy results in USD with `max_stops=0`; the parser also rejects any returned itinerary containing more than one leg.

The sample is the 400 largest 2025 Q4 contiguous-state city-pair markets in DOT Domestic Airfare Consumer Report Table 1, ranked by passengers per day. Because Table 1 markets can combine airports, the upstream task chooses the highest-passenger Table 1a airport pair for each market when available and otherwise uses each city market's principal Table 1a airport. This yields 400 directional airport pairs in the report's `city1` → `city2` ordering. The source rank, city names, reporting quarter, and airport mapping method are retained with every fare record.

One run makes 2,800 route-date queries (400 routes × 7 dates). The collector calls `sleep(0.3)` between every consecutive route-date query, including after a failed route-date before moving to the next one. That creates a 14-minute delay floor per complete run before network and retry time.

The raw table is deduplicated on:

```text
(scrape_date, origin, destination, departure_date,
 carrier_name, departure_time)
```

A same-date rerun replaces the prior record for that key. Durable data are written as Zstandard-compressed daily Parquet partitions:

```text
output/raw_fares/year=YYYY/month=MM/scrape_date=YYYY-MM-DD/fares.parquet
```

Each partition has a colocated `fares.parquet_codebook.txt`, and `output/raw_fares_manifest.txt` records file count, row count, and date coverage. DuckDB is used only as an in-memory query engine over the Parquets. Analysis creates two clean views:

- `clean_daily_min_fares`: deterministic lowest returned itinerary fare in each carrier-route-departure-date cell.
- `clean_carrier_average_fares`: average returned itinerary fare in the same cell.

## Analysis

After collecting at least two target weeks with complete seven-day profiles:

```bash
cd tasks/airline_pricing/estimate_day_of_week_pricing
make analyze
```

The non-parametric estimator uses a matched cell indexed by aggregation method, purchase date, route, carrier, and target departure week. Including purchase date in the cell means each seven-day comparison was observed during the same scrape. For cell (g) and departure day (d):

\[
\widetilde P_{gd}=P_{gd}-\bar P_g,
\qquad
\widetilde p_{gd}=\log(P_{gd})-\overline{\log(P)}_g.
\]

The reported percentage spread is the exact geometric-mean conversion:

\[
100\{\exp(\widetilde p_{gd})-1\}.
\]

The configured main sample requires all seven departure days in each matched cell. Means, medians, standard errors, and 95% intervals are reported by departure weekday, with mean inference clustered by target week.

The parametric specification is estimated separately for daily minima and carrier averages:

\[
\log(P_{icwdt})=
\sum_{k\ne \text{Wed}}\beta_k 1[D_{dep}=k]
+\alpha_{icw}+\gamma\,lead\_days+\varepsilon_{icwdt}.
\]

Here `alpha_icw` is a route × carrier × target-week fixed effect. Wednesday is the default reference day. Standard errors cluster by target week by default, and a joint Wald test evaluates whether all six reported departure-day coefficients are zero. Change `cluster_variable` in `config/params.yaml` to `route_id` only when the number of route clusters is large enough for credible clustered inference.

## Outputs

- `raw_fares/.../fares.parquet`: daily deduplicated raw itinerary records, partitioned by UTC scrape date.
- `raw_fares/.../fares.parquet_codebook.txt`: schema, filters, coverage, and sample for each daily partition.
- `raw_fares_manifest.txt`: dataset-level file, row, and date-coverage summary.
- `fare_panel.parquet`: stacked daily-minimum and carrier-average analysis inputs.
- `demeaned_fare_panel.parquet`: complete weekly cells with dollar, log, and exact percentage deviations.
- `table1_demeaned_summary.csv`: overall weekday summary with week-clustered intervals.
- `table1_carrier_summary.csv`: legacy versus budget/LCC weekday summary.
- `table2_regression.csv`, `.txt`, `.tex`: fixed-effect regressions and joint Wald tests.
- `fig1_weekly_fare_profile.pdf`: matched weekly profile with 95% intervals and a zero line.
- `fig2_carrier_decomposition.pdf`: legacy versus budget/LCC profiles for both aggregation methods.
- `fig3_booking_vs_departure_heatmap.pdf`: purchase-day × departure-day matrices for both aggregation methods.

Every Parquet or figure has a plain-text codebook or description produced by the same pipeline.

## Tests

```bash
cd tasks/airline_pricing/estimate_day_of_week_pricing
make test
```

The suite checks fast-flights result parsing, airline-code mapping, nonstop filters, horizon and query construction, the fixed 0.3-second inter-query delay, partitioned-Parquet replacement semantics, both clean views, complete-week filtering, demeaning identities, and an end-to-end storage-to-estimator path.

## Automation

The repository workflow `.github/workflows/collect_flight_prices.yml` runs at 03:00 UTC, rebuilds the pinned BTS route input, restores the rolling Parquet dataset, collects once, saves the updated dataset cache, and uploads that day's partition and metadata as an artifact.

A local cron entry is usually more durable because GitHub caches and artifacts have retention limits. Edit the repository path and virtual-environment path:

```cron
CRON_TZ=UTC
0 3 * * * cd /path/to/flights/tasks/airline_pricing/estimate_day_of_week_pricing/code && /opt/anaconda3/envs/flights/bin/python cli.py --run-once >> ../output/collection.log 2>&1
```

## Interpretation limits

- Google Flights data structures and the `fast-flights` parser can change. A failed single-query test is a data-quality stop, not evidence of no available flights.
- `fast-flights` 3.1 can raise `IndexError` when Google's structured response contains no flight section and no airline metadata. The collector treats that confirmed empty-response shape as a missing route-date rather than aborting the daily batch.
- DOT Table 1 city pairs are directionless. This pipeline collects one representative airport pair in the report's stored city order, not every airport combination or both directions; interpret route-level results accordingly.
- `fast-flights` 3.1 exposes itinerary airlines, price, local times, legs, and duration, but not flight numbers or fare-brand labels. Those database fields therefore remain null/`Unknown`.
- Version 3.1 does not expose a distinct operating-carrier field. The collector maps the first itinerary airline through returned airline metadata and the configured aliases.
- Some airlines, especially Southwest on some searches, may not expose a bookable price on Google Flights. Missing carriers must not be interpreted as expensive carriers.
- Displayed card prices can differ in baggage, refundability, seat choice, loyalty status, or point-of-sale conditions. `fare_category` should be used for sensitivity checks once coverage is adequate.
- “Best day to buy” is not identified from a single cross-section. The daily schedule builds repeated matched weeks; inspect Figure 3 and then extend the regression with purchase-day indicators only after the panel has enough independent weeks.
- Automated access must comply with the site’s current terms and operational limits. The collector uses `fast-flights` HTTPS requests with modest configured delays and no browser automation, CAPTCHA bypass, or stealth evasion.
