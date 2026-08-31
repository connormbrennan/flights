# Import BTS top city-pair markets

This task downloads the configured quarter of the U.S. Department of Transportation Domestic Airfare Consumer Report tables and produces the 400 largest contiguous-state city-pair markets ranked by passengers per day.

Run from the repository root:

```bash
make -C tasks/airline_pricing/import_bts_city_pairs
```

The reporting year, quarter, sample size, and DOT DataHub dataset identifiers are fixed in `config/params.yaml`. Pinning the quarter makes the route sample reproducible rather than allowing a new report release to silently change it.

DOT Table 1 markets are directionless city markets, while `fast-flights` needs airport codes. The output therefore preserves the DOT city-pair rank and represents each market with the highest-passenger Table 1a airport pair. When Table 1a does not list that exact city pair, the task uses each endpoint's principal airport, defined by total Table 1a passengers in the same quarter. The collection direction follows Table 1's `city1` to `city2` ordering; the reverse direction is not duplicated.

Outputs:

- `output/top_400_city_pairs.parquet`: ranked routes and source attributes, Zstandard compressed.
- `output/top_400_city_pairs.parquet_codebook.txt`: sources, reporting period, mapping method, schema, and sample rows.

Official sources:

- [Consumer Airfare Report Table 1](https://data.transportation.gov/Aviation/Consumer-Airfare-Report-Table-1-Top-1-000-Contiguo/4f3n-jbg2)
- [Consumer Airfare Report Table 1a](https://data.transportation.gov/Aviation/Consumer-Airfare-Report-Table-1a-All-U-S-Airport-P/tfrh-tu9e)
