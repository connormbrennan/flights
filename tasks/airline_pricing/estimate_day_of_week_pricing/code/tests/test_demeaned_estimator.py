import pandas as pd
import pytest

from analysis.demeaned_estimator import prepare_demeaned_panel


def test_demeaning_matches_weekly_arithmetic_mean():
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    prices = [70, 80, 90, 100, 110, 120, 130]
    panel = pd.DataFrame(
        {
            "aggregation_type": ["daily_minimum"] * 7,
            "scrape_date": [pd.Timestamp("2026-08-31").date()] * 7,
            "scrape_dow": ["Mon"] * 7,
            "origin": ["LAX"] * 7,
            "destination": ["BOS"] * 7,
            "departure_date": pd.date_range("2026-10-26", periods=7),
            "departure_dow": days,
            "target_week_id": ["2026-W44"] * 7,
            "lead_days": list(range(56, 63)),
            "carrier_name": ["JetBlue"] * 7,
            "fare_usd": prices,
            "observed_flights": [1] * 7,
        }
    )
    params = {
        "analysis": {
            "departure_day_order": days,
            "minimum_departure_days_per_panel": 7,
        },
        "carrier_categories": {
            "budget": {"label": "Budget/LCCs", "carriers": ["JetBlue"]}
        },
    }

    result = prepare_demeaned_panel(panel, params)

    assert result["weekly_mean_fare"].unique().tolist() == [100.0]
    assert result["demeaned_fare_usd"].tolist() == [-30, -20, -10, 0, 10, 20, 30]
    assert result["demeaned_fare_usd"].sum() == pytest.approx(0)
    assert result["demeaned_log_fare"].sum() == pytest.approx(0)
    assert result["carrier_category"].unique().tolist() == ["Budget/LCCs"]


def test_incomplete_week_is_excluded():
    panel = pd.DataFrame(
        {
            "aggregation_type": ["daily_minimum"] * 6,
            "scrape_date": [pd.Timestamp("2026-08-31").date()] * 6,
            "scrape_dow": ["Mon"] * 6,
            "origin": ["LAX"] * 6,
            "destination": ["BOS"] * 6,
            "departure_date": pd.date_range("2026-10-26", periods=6),
            "departure_dow": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
            "target_week_id": ["2026-W44"] * 6,
            "lead_days": list(range(56, 62)),
            "carrier_name": ["JetBlue"] * 6,
            "fare_usd": [100] * 6,
            "observed_flights": [1] * 6,
        }
    )
    params = {
        "analysis": {
            "departure_day_order": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
            "minimum_departure_days_per_panel": 7,
        },
        "carrier_categories": {},
    }

    with pytest.raises(ValueError, match="No panels contain at least 7"):
        prepare_demeaned_panel(panel, params)
