from datetime import date, datetime
from unittest.mock import patch

from scraper.google_flights import (
    build_fast_flights_query,
    collect_prices,
    scrape_route_date,
    target_week_dates,
)


def test_target_week_is_monday_through_sunday_at_56_to_62_days():
    scrape_date = date(2026, 8, 31)
    dates = target_week_dates(scrape_date, 8)

    assert dates[0].weekday() == 0
    assert dates[-1].weekday() == 6
    assert [(departure - scrape_date).days for departure in dates] == list(range(56, 63))


def test_target_week_rounds_forward_to_next_monday():
    scrape_date = date(2026, 9, 1)
    dates = target_week_dates(scrape_date, 8)

    assert (dates[0] - scrape_date).days == 62
    assert dates[0].weekday() == 0


def test_fast_flights_query_encodes_requested_filters():
    params = {
        "direct_only": True,
        "cabin": "economy",
        "currency": "USD",
        "language": "en-US",
        "adults": 1,
        "hide_separate_and_self_transfer": True,
        "exclude_basic_economy": False,
    }
    query = build_fast_flights_query("LAX", "BOS", date(2026, 10, 26), params)
    flight = query.flight_data[0]

    assert query.get_trip_type() == "one-way"
    assert query.get_seat_type() == "economy"
    assert query.currency == "USD"
    assert query.language == "en-US"
    assert flight.date == "2026-10-26"
    assert flight.from_airport.airport == "LAX"
    assert flight.to_airport.airport == "BOS"
    assert flight.max_stops == 0


def test_collection_sleeps_point_three_seconds_between_route_date_queries():
    params = {
        "target_weeks_out": 8,
        "collection": {
            "maximum_retries": 1,
            "backoff_base_seconds": 5.0,
            "sleep_seconds_between_route_date_queries": 0.3,
        },
    }
    routes = [{"origin": "LAX", "destination": "BOS"}]
    fake_record = {"fare_usd": 100}

    with patch(
        "scraper.google_flights.scrape_route_date", return_value=[fake_record]
    ), patch("scraper.google_flights.time.sleep") as sleep:
        records, failures = collect_prices(
            params,
            routes,
            scrape_date=date(2026, 8, 31),
        )

    assert len(records) == 7
    assert failures == []
    assert sleep.call_count == 6
    assert all(call.args == (0.3,) for call in sleep.call_args_list)


def test_fast_flights_empty_payload_parser_error_becomes_no_results():
    params = {
        "direct_only": True,
        "cabin": "economy",
        "currency": "USD",
        "language": "en-US",
        "adults": 1,
        "hide_separate_and_self_transfer": True,
        "exclude_basic_economy": False,
        "carrier_aliases": {},
        "airline_codes": {},
    }

    with patch("scraper.google_flights.get_flights", side_effect=IndexError):
        records = scrape_route_date(
            {"origin": "EWR", "destination": "PBI"},
            date(2026, 10, 26),
            datetime(2026, 8, 31),
            params,
        )

    assert records == []
