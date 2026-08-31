# Purpose: expose explicit fast-flights collection, single-query test, and analysis commands.
# Inputs: config/params.yaml, the BTS route table, Google Flights, or raw-fare Parquets.
# Outputs: partitioned raw Parquets, analysis tables, Parquets, and figures.
# Run: python3 cli.py --run-once | --test | --analyze [--scrape-date YYYY-MM-DD].

import argparse
import json
from datetime import date

from config import OUTPUT_DIR, load_airline_params, load_routes
from scraper.google_flights import collect_prices


parser = argparse.ArgumentParser(description="Collect and analyze day-of-week airline fares")
command = parser.add_mutually_exclusive_group(required=True)
command.add_argument("--run-once", action="store_true", help="collect all configured routes and dates")
command.add_argument("--test", action="store_true", help="run one fast-flights query and do not save")
command.add_argument("--analyze", action="store_true", help="build estimators, regressions, tables, and plots")
parser.add_argument(
    "--scrape-date",
    type=date.fromisoformat,
    help="override the target-week reference date for an unsaved query test (YYYY-MM-DD)",
)
arguments = parser.parse_args()

if arguments.run_once and arguments.scrape_date:
    parser.error("--scrape-date is allowed only with --test; live fares cannot be backdated")

params = load_airline_params()
raw_fares_dir = OUTPUT_DIR / "raw_fares"
raw_manifest_path = OUTPUT_DIR / "raw_fares_manifest.txt"

if arguments.test or arguments.run_once:
    routes = load_routes()
    records, failures = collect_prices(
        params,
        routes,
        scrape_date=arguments.scrape_date,
        test_mode=arguments.test,
    )
    if arguments.test:
        print(json.dumps(records, indent=2))
        print(f"Single-query test parsed {len(records)} records; nothing was saved.")
    else:
        from storage.database import connect_database, upsert_records

        saved_rows = upsert_records(raw_fares_dir, records, raw_manifest_path)
        connection = connect_database(raw_fares_dir)
        total_rows = connection.execute("SELECT COUNT(*) FROM raw_fares").fetchone()[0]
        connection.close()
        print(
            f"Saved or updated {saved_rows} records; the Parquet dataset now contains "
            f"{total_rows} rows."
        )
    for failure in failures:
        print(f"WARNING: {failure}")

if arguments.analyze:
    from analysis.demeaned_estimator import run_demeaned_analysis
    from analysis.plots import generate_plots
    from analysis.regression import run_regressions

    if not raw_manifest_path.exists():
        raise FileNotFoundError("No raw_fares Parquet dataset found; run --run-once first")
    panel, summary, carrier_summary = run_demeaned_analysis(
        raw_fares_dir,
        OUTPUT_DIR,
        params,
    )
    run_regressions(panel, OUTPUT_DIR, params)
    generate_plots(panel, summary, carrier_summary, OUTPUT_DIR, params)
    print(f"Analysis complete. Outputs are in {OUTPUT_DIR}.")
