from datetime import date, timedelta

from analysis.demeaned_estimator import prepare_demeaned_panel
from storage.database import connect_database, load_analysis_panel, upsert_records


def test_storage_to_demeaning_pipeline(tmp_path):
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    records = []
    for offset, day_name in enumerate(days):
        departure_date = date(2026, 10, 26) + timedelta(days=offset)
        records.append(
            {
                "scrape_timestamp_utc": "2026-08-31T03:00:00+00:00",
                "scrape_date": "2026-08-31",
                "scrape_dow": "Mon",
                "origin": "LAX",
                "destination": "BOS",
                "departure_date": departure_date.isoformat(),
                "departure_dow": day_name,
                "target_week_id": "2026-W44",
                "lead_days": 56 + offset,
                "carrier_name": "JetBlue",
                "flight_numbers": f"B6{420 + offset}",
                "departure_time": f"{6 + offset}:00 AM",
                "arrival_time": f"{10 + offset}:00 AM",
                "duration_minutes": 240,
                "fare_usd": 100 + 10 * offset,
                "fare_category": "Basic Economy",
            }
        )

    raw_fares_dir = tmp_path / "raw_fares"
    upsert_records(raw_fares_dir, records)
    connection = connect_database(raw_fares_dir)
    panel = load_analysis_panel(connection)
    connection.close()

    params = {
        "analysis": {
            "departure_day_order": days,
            "minimum_departure_days_per_panel": 7,
        },
        "carrier_categories": {
            "budget": {"label": "Budget/LCCs", "carriers": ["JetBlue"]}
        },
    }
    demeaned = prepare_demeaned_panel(panel, params)

    assert len(demeaned) == 14
    group_sums = demeaned.groupby("aggregation_type", observed=True)["demeaned_fare_usd"].sum()
    assert (group_sums.abs() < 1e-10).all()
