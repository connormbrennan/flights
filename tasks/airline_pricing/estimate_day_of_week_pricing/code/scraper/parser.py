# Purpose: translate fast-flights 3.x itinerary objects into the storage schema.
# Inputs: fast_flights.parser.ResultList plus configured carrier aliases and codes.
# Outputs: dictionaries for valid one-leg itineraries with positive displayed prices.
# Run: imported by google_flights.py; test with pytest tests/test_parser.py.


def format_local_time(time_parts):
    hour, minute = time_parts
    suffix = "AM" if hour < 12 else "PM"
    display_hour = hour % 12 or 12
    return f"{display_hour}:{minute:02d} {suffix}"


def canonical_carrier(value, carrier_aliases, airline_codes):
    if value in airline_codes:
        return airline_codes[value]
    for canonical_name, aliases in carrier_aliases.items():
        names = [canonical_name] + aliases
        if any(value.casefold() == name.casefold() for name in names):
            return canonical_name
    return value.strip()


def parse_fast_flights_results(results, carrier_aliases, airline_codes, direct_only=True):
    # fast-flights returns airline codes on itineraries and a code-name metadata map.
    metadata_names = {
        airline.code: airline.name
        for airline in getattr(getattr(results, "metadata", None), "airlines", [])
    }
    parsed_records = []

    for itinerary in results:
        legs = itinerary.flights
        if direct_only and len(legs) != 1:
            continue
        if not legs or not itinerary.airlines or itinerary.price is None or itinerary.price <= 0:
            continue

        # Version 3.1 exposes itinerary airlines but not a separate operating-carrier field.
        airline_value = itinerary.airlines[0]
        airline_name = metadata_names.get(airline_value, airline_value)
        carrier_name = canonical_carrier(airline_name, carrier_aliases, airline_codes)
        leg = legs[0]

        parsed_records.append(
            {
                "carrier_name": carrier_name,
                "flight_numbers": None,
                "departure_time": format_local_time(leg.departure.time),
                "arrival_time": format_local_time(leg.arrival.time),
                "duration_minutes": int(leg.duration),
                "fare_usd": float(itinerary.price),
                "fare_category": "Unknown",
            }
        )
    return parsed_records
