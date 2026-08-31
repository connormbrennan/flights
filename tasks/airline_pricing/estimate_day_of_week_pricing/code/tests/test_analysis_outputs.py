from datetime import date, datetime, timedelta, timezone

from analysis.demeaned_estimator import run_demeaned_analysis
from analysis.plots import generate_plots
from analysis.regression import run_regressions
from config import load_airline_params
from storage.database import upsert_records


def test_full_analysis_writes_all_outputs_and_can_rerun(tmp_path):
    params = load_airline_params()
    records = []
    day_names = params["analysis"]["departure_day_order"]
    carrier_names = ["Delta", "JetBlue"]

    for week_offset in range(8):
        target_monday = date(2026, 11, 2) + timedelta(weeks=week_offset)
        target_week_id = f"2026-W{target_monday.isocalendar().week:02d}"
        for scrape_offset in range(2):
            scrape_date = date(2026, 9, 1) + timedelta(weeks=week_offset, days=scrape_offset)
            scrape_timestamp = datetime.combine(
                scrape_date,
                datetime.min.time(),
                tzinfo=timezone.utc,
            )
            for carrier_index, carrier_name in enumerate(carrier_names):
                for day_offset, day_name in enumerate(day_names):
                    departure_date = target_monday + timedelta(days=day_offset)
                    records.append(
                        {
                            "scrape_timestamp_utc": scrape_timestamp.isoformat(),
                            "scrape_date": scrape_date.isoformat(),
                            "scrape_dow": scrape_date.strftime("%a"),
                            "origin": "LAX",
                            "destination": "BOS",
                            "departure_date": departure_date.isoformat(),
                            "departure_dow": day_name,
                            "target_week_id": target_week_id,
                            "lead_days": (departure_date - scrape_date).days,
                            "carrier_name": carrier_name,
                            "flight_numbers": f"ZZ{100 + day_offset}",
                            "departure_time": f"{6 + carrier_index}:00 AM",
                            "arrival_time": f"{2 + carrier_index}:00 PM",
                            "duration_minutes": 330,
                            "fare_usd": (
                                140
                                + 8 * day_offset
                                + 10 * carrier_index
                                + 4 * week_offset
                                + 1.5
                                * (
                                    (
                                        day_offset
                                        + 2 * week_offset
                                        + carrier_index
                                        + scrape_offset
                                    )
                                    % 7
                                )
                            ),
                            "fare_category": "Basic Economy",
                        }
                    )

    raw_fares_dir = tmp_path / "raw_fares"
    upsert_records(raw_fares_dir, records)

    panel, summary, carrier_summary = run_demeaned_analysis(
        raw_fares_dir,
        tmp_path,
        params,
    )
    regression_results, fit_statistics = run_regressions(panel, tmp_path, params)
    generate_plots(panel, summary, carrier_summary, tmp_path, params)

    # A normal rerun must replace Parquets cleanly rather than fail on existing outputs.
    run_demeaned_analysis(raw_fares_dir, tmp_path, params)

    expected_outputs = [
        "fare_panel.parquet",
        "fare_panel.parquet_codebook.txt",
        "demeaned_fare_panel.parquet",
        "demeaned_fare_panel.parquet_codebook.txt",
        "table1_demeaned_summary.csv",
        "table1_carrier_summary.csv",
        "table2_regression.csv",
        "table2_regression.txt",
        "table2_regression.tex",
        "fig1_weekly_fare_profile.pdf",
        "fig1_weekly_fare_profile.pdf_description.txt",
        "fig2_carrier_decomposition.pdf",
        "fig2_carrier_decomposition.pdf_description.txt",
        "fig3_booking_vs_departure_heatmap.pdf",
        "fig3_booking_vs_departure_heatmap.pdf_description.txt",
    ]
    assert all((tmp_path / output_name).is_file() for output_name in expected_outputs)
    assert len(regression_results) == 14
    assert len(fit_statistics) == 2
