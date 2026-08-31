from fast_flights.model import (
    Airline,
    Airport,
    CarbonEmission,
    Flights,
    JsMetadata,
    SimpleDatetime,
    SingleFlight,
)
from fast_flights.parser import ResultList

from scraper.parser import parse_fast_flights_results


CARRIER_ALIASES = {
    "American Airlines": ["American", "American Airlines"],
    "JetBlue": ["JetBlue", "JetBlue Airways"],
}
AIRLINE_CODES = {"AA": "American Airlines", "B6": "JetBlue"}


def make_leg(origin="LAX", destination="BOS", departure_time=(6, 5), arrival_time=(14, 30)):
    return SingleFlight(
        from_airport=Airport(name="Los Angeles", code=origin),
        to_airport=Airport(name="Boston", code=destination),
        departure=SimpleDatetime(date=(2026, 10, 26), time=departure_time),
        arrival=SimpleDatetime(date=(2026, 10, 26), time=arrival_time),
        duration=325,
        plane_type="Airbus A321",
    )


def make_results(price=250, airlines=None, legs=None):
    results = ResultList(
        [
            Flights(
                type="best",
                price=price,
                airlines=airlines or ["B6"],
                flights=legs or [make_leg()],
                carbon=CarbonEmission(typical_on_route=500000, emission=480000),
            )
        ]
    )
    results.metadata = JsMetadata(
        airlines=[Airline(code="B6", name="JetBlue Airways")],
        alliances=[],
    )
    return results


def test_parse_fast_flights_direct_itinerary():
    parsed = parse_fast_flights_results(
        make_results(),
        CARRIER_ALIASES,
        AIRLINE_CODES,
    )

    assert parsed == [
        {
            "carrier_name": "JetBlue",
            "flight_numbers": None,
            "departure_time": "6:05 AM",
            "arrival_time": "2:30 PM",
            "duration_minutes": 325,
            "fare_usd": 250.0,
            "fare_category": "Unknown",
        }
    ]


def test_parser_uses_configured_code_without_metadata():
    results = make_results(airlines=["AA"])
    results.metadata = JsMetadata(airlines=[], alliances=[])

    parsed = parse_fast_flights_results(results, CARRIER_ALIASES, AIRLINE_CODES)

    assert parsed[0]["carrier_name"] == "American Airlines"


def test_parser_rejects_connecting_or_unpriced_itineraries():
    connecting = make_results(
        legs=[
            make_leg(destination="JFK"),
            make_leg(origin="JFK", departure_time=(16, 0), arrival_time=(18, 0)),
        ]
    )
    unpriced = make_results(price=0)

    assert parse_fast_flights_results(connecting, CARRIER_ALIASES, AIRLINE_CODES) == []
    assert parse_fast_flights_results(unpriced, CARRIER_ALIASES, AIRLINE_CODES) == []
