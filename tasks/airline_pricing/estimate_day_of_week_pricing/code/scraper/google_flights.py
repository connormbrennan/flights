# Purpose: collect one-way economy nonstop prices with the fast-flights API.
# Inputs: config/params.yaml and Google Flights data fetched by fast-flights 3.x.
# Outputs: structured records returned to the CLI for partitioned Parquet storage.
# Run: python ../code/cli.py --run-once, or use --test for one unsaved query.

import time
from datetime import date, datetime, timedelta, timezone

from fast_flights import FlightQuery, Passengers, create_query, get_flights

from scraper.parser import parse_fast_flights_results


def target_week_dates(scrape_date, target_weeks_out):
    # Select the first Monday at least N full weeks away, giving lead times of 56--62 days.
    earliest_date = scrape_date + timedelta(weeks=target_weeks_out)
    days_until_monday = (-earliest_date.weekday()) % 7
    target_monday = earliest_date + timedelta(days=days_until_monday)
    return [target_monday + timedelta(days=offset) for offset in range(7)]


def build_fast_flights_query(origin, destination, departure_date, params):
    maximum_stops = 0 if params["direct_only"] else None
    return create_query(
        flights=[
            FlightQuery(
                date=departure_date.isoformat(),
                from_airport=origin,
                to_airport=destination,
                max_stops=maximum_stops,
            )
        ],
        seat=params["cabin"],
        trip="one-way",
        passengers=Passengers(adults=params["adults"]),
        language=params["language"],
        currency=params["currency"],
        max_stops=maximum_stops,
        hide_separate_and_self_transfer=params["hide_separate_and_self_transfer"],
        exclude_basic_economy=params["exclude_basic_economy"],
    )


def scrape_route_date(route, departure_date, scrape_timestamp, params):
    query = build_fast_flights_query(
        route["origin"],
        route["destination"],
        departure_date,
        params,
    )
    try:
        results = get_flights(query)
    except IndexError:
        # fast-flights 3.1 indexes missing airline metadata before checking whether
        # Google's payload contains no flights. Treat that known empty shape as no data.
        return []
    parsed_results = parse_fast_flights_results(
        results,
        params["carrier_aliases"],
        params["airline_codes"],
        direct_only=params["direct_only"],
    )

    records = []
    seen_itineraries = set()
    for parsed in parsed_results:
        itinerary_key = (
            parsed["carrier_name"],
            parsed["departure_time"],
            parsed["arrival_time"],
            parsed["fare_usd"],
        )
        if itinerary_key in seen_itineraries:
            continue
        seen_itineraries.add(itinerary_key)

        week_year, week_number, _ = departure_date.isocalendar()
        record = {
            "scrape_timestamp_utc": scrape_timestamp.isoformat(),
            "scrape_date": scrape_timestamp.date().isoformat(),
            "scrape_dow": scrape_timestamp.strftime("%a"),
            "origin": route["origin"],
            "destination": route["destination"],
            "departure_date": departure_date.isoformat(),
            "departure_dow": departure_date.strftime("%a"),
            "target_week_id": f"{week_year}-W{week_number:02d}",
            "lead_days": (departure_date - scrape_timestamp.date()).days,
            "city_pair_rank": route.get("city_pair_rank"),
            "origin_city": route.get("origin_city"),
            "destination_city": route.get("destination_city"),
            "bts_year": route.get("bts_year"),
            "bts_quarter": route.get("bts_quarter"),
            "city_pair_passengers_per_day": route.get("city_pair_passengers_per_day"),
            "representative_pair_method": route.get("representative_pair_method"),
        }
        record.update(parsed)
        records.append(record)
    return records


def collect_prices(params, routes, scrape_date=None, test_mode=False):
    if scrape_date is None:
        scrape_timestamp = datetime.now(timezone.utc)
        scrape_date = scrape_timestamp.date()
    else:
        scrape_timestamp = datetime.combine(scrape_date, datetime.min.time(), tzinfo=timezone.utc)
    dates = target_week_dates(scrape_date, params["target_weeks_out"])
    if test_mode:
        dates = dates[:1]
        routes = routes[:1]

    collection_params = params["collection"]
    records = []
    failures = []

    query_plan = [(route, departure_date) for route in routes for departure_date in dates]
    for query_index, (route, departure_date) in enumerate(query_plan):
        query_records = None
        last_error = None
        for attempt in range(collection_params["maximum_retries"]):
            try:
                query_records = scrape_route_date(
                    route,
                    departure_date,
                    scrape_timestamp,
                    params,
                )
                if not query_records:
                    last_error = RuntimeError(
                        "fast-flights returned no valid nonstop USD fares"
                    )
                    break
                break
            except Exception as error:
                last_error = error
                if attempt + 1 < collection_params["maximum_retries"]:
                    backoff = collection_params["backoff_base_seconds"] * (2**attempt)
                    time.sleep(backoff)

        if query_records:
            records.extend(query_records)
        else:
            failures.append(
                f"{route['origin']}-{route['destination']} {departure_date}: {last_error}"
            )

        # Apply the requested fixed pause strictly between consecutive route-date queries.
        if not test_mode and query_index + 1 < len(query_plan):
            time.sleep(collection_params["sleep_seconds_between_route_date_queries"])

    if failures and not records:
        raise RuntimeError("All flight queries failed:\n" + "\n".join(failures))
    return records, failures
