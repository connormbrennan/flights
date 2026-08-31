# Purpose: build a reproducible airport representation of the top U.S. city-pair markets.
# Inputs: DOT DataHub Consumer Airfare Report Tables 1 and 1a; config/params.yaml.
# Outputs: ../output/top_400_city_pairs.parquet and its plain-text codebook.
# Run: make -C tasks/airline_pricing/import_bts_city_pairs.

import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import duckdb
import numpy as np
import pandas as pd
import yaml


CODE_DIR = Path(__file__).resolve().parent
TASK_DIR = CODE_DIR.parent
REPO_DIR = TASK_DIR.parents[2]
PARAMS_PATH = REPO_DIR / "config" / "params.yaml"
OUTPUT_PATH = TASK_DIR / "output" / "top_400_city_pairs.parquet"
CODEBOOK_PATH = TASK_DIR / "output" / "top_400_city_pairs.parquet_codebook.txt"

with PARAMS_PATH.open(encoding="utf-8") as stream:
    params = yaml.safe_load(stream)["airline_pricing"]["route_sample"]

source_year = int(params["bts_year"])
source_quarter = int(params["bts_quarter"])
top_n = int(params["number_of_city_pairs"])
table_1_id = params["table_1_dataset_id"]
table_1a_id = params["table_1a_dataset_id"]
datahub_root = "https://data.transportation.gov/resource"


def read_datahub(dataset_id, selected_columns, order, limit):
    # The same small reader is used for the city-pair ranking and airport-pair crosswalk.
    query = urlencode(
        {
            "$select": ",".join(selected_columns),
            "$where": f"year={source_year} AND quarter={source_quarter}",
            "$order": order,
            "$limit": limit,
        }
    )
    url = f"{datahub_root}/{dataset_id}.json?{query}"
    request = Request(url, headers={"User-Agent": "flights-research/1.0"})
    with urlopen(request, timeout=120) as response:
        records = json.load(response)
    if not records:
        raise ValueError(f"DOT DataHub returned no rows for dataset {dataset_id}")
    return pd.DataFrame(records), url


table_1_columns = [
    "year",
    "quarter",
    "citymarketid_1",
    "citymarketid_2",
    "city1",
    "city2",
    "nsmiles",
    "passengers",
    "fare",
]
city_pairs, table_1_url = read_datahub(
    table_1_id,
    table_1_columns,
    "passengers DESC,citymarketid_1,citymarketid_2",
    top_n,
)

table_1a_columns = [
    "year",
    "quarter",
    "citymarketid_1",
    "citymarketid_2",
    "city1",
    "city2",
    "airport_1",
    "airport_2",
    "passengers",
]
airport_pairs, table_1a_url = read_datahub(
    table_1a_id,
    table_1a_columns,
    "citymarketid_1,citymarketid_2,passengers DESC,airport_1,airport_2",
    50000,
)

numeric_columns = ["year", "quarter", "citymarketid_1", "citymarketid_2", "passengers"]
for column in numeric_columns:
    city_pairs[column] = pd.to_numeric(city_pairs[column])
    airport_pairs[column] = pd.to_numeric(airport_pairs[column])
city_pairs["nsmiles"] = pd.to_numeric(city_pairs["nsmiles"])
city_pairs["fare"] = pd.to_numeric(city_pairs["fare"])

# Table 1 is the city-market population. Re-sort locally so the rank is deterministic.
city_pairs = city_pairs.sort_values(
    ["passengers", "citymarketid_1", "citymarketid_2"],
    ascending=[False, True, True],
).head(top_n)
city_pairs["city_pair_rank"] = np.arange(1, len(city_pairs) + 1)

# For multi-airport markets, use the most-traveled airport pair within each city pair.
best_airport_pair = (
    airport_pairs.sort_values(
        ["citymarketid_1", "citymarketid_2", "passengers", "airport_1", "airport_2"],
        ascending=[True, True, False, True, True],
    )
    .drop_duplicates(["citymarketid_1", "citymarketid_2"], keep="first")
    [["citymarketid_1", "citymarketid_2", "airport_1", "airport_2", "passengers"]]
    .rename(columns={"passengers": "airport_pair_passengers_per_day"})
)

# Table 1a omits some pairs where neither endpoint is a multi-airport city. Infer each
# endpoint's principal airport from its total Table 1a traffic in the same quarter.
origin_airports = airport_pairs[["citymarketid_1", "airport_1", "passengers"]].rename(
    columns={"citymarketid_1": "citymarketid", "airport_1": "airport"}
)
destination_airports = airport_pairs[["citymarketid_2", "airport_2", "passengers"]].rename(
    columns={"citymarketid_2": "citymarketid", "airport_2": "airport"}
)
primary_airports = pd.concat([origin_airports, destination_airports], ignore_index=True)
primary_airports = (
    primary_airports.groupby(["citymarketid", "airport"], as_index=False)["passengers"]
    .sum()
    .sort_values(["citymarketid", "passengers", "airport"], ascending=[True, False, True])
    .drop_duplicates("citymarketid", keep="first")
    .set_index("citymarketid")["airport"]
)

routes = city_pairs.merge(
    best_airport_pair,
    on=["citymarketid_1", "citymarketid_2"],
    how="left",
    validate="one_to_one",
)
has_exact_airport_pair = routes["airport_1"].notna() & routes["airport_2"].notna()
routes["origin"] = routes["airport_1"].fillna(routes["citymarketid_1"].map(primary_airports))
routes["destination"] = routes["airport_2"].fillna(
    routes["citymarketid_2"].map(primary_airports)
)
routes["representative_pair_method"] = np.where(
    has_exact_airport_pair,
    "highest_passenger_airport_pair_in_city_pair",
    "principal_airport_for_each_city_market",
)

if len(routes) != top_n:
    raise ValueError(f"Expected {top_n} city pairs, found {len(routes)}")
if routes[["origin", "destination"]].isna().any().any():
    missing = routes.loc[
        routes[["origin", "destination"]].isna().any(axis=1), ["city1", "city2"]
    ]
    raise ValueError(f"Could not map all city markets to airports:\n{missing.to_string(index=False)}")
if routes["city_pair_rank"].duplicated().any():
    raise ValueError("City-pair ranks are not unique")

routes = routes.rename(
    columns={
        "year": "bts_year",
        "quarter": "bts_quarter",
        "citymarketid_1": "origin_city_market_id",
        "citymarketid_2": "destination_city_market_id",
        "city1": "origin_city",
        "city2": "destination_city",
        "nsmiles": "city_pair_nonstop_miles",
        "passengers": "city_pair_passengers_per_day",
        "fare": "city_pair_average_fare_usd",
    }
)
routes = routes[
    [
        "city_pair_rank",
        "bts_year",
        "bts_quarter",
        "origin_city_market_id",
        "destination_city_market_id",
        "origin_city",
        "destination_city",
        "origin",
        "destination",
        "city_pair_nonstop_miles",
        "city_pair_passengers_per_day",
        "city_pair_average_fare_usd",
        "airport_pair_passengers_per_day",
        "representative_pair_method",
    ]
].sort_values("city_pair_rank")

OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
connection = duckdb.connect()
connection.register("routes_to_write", routes)
safe_output_path = str(OUTPUT_PATH).replace("'", "''")
connection.execute(
    f"COPY routes_to_write TO '{safe_output_path}' (FORMAT PARQUET, COMPRESSION ZSTD)"
)
connection.close()

method_counts = routes["representative_pair_method"].value_counts().to_string()
codebook_lines = [
    "top_400_city_pairs.parquet codebook",
    "",
    f"Rows: {len(routes)}",
    f"Columns: {len(routes.columns)}",
    f"Reporting period: {source_year} Q{source_quarter}",
    "Ranking: descending Table 1 passengers per day; DOT city-pair markets are directionless.",
    "Query orientation: Table 1 city1 airport to city2 airport; reverse directions are not added.",
    "Airport mapping: highest-passenger Table 1a airport pair where available; otherwise each "
    "city market's highest-total-passenger airport in Table 1a.",
    "Filters: Table 1 top contiguous-state city-pair markets for the configured quarter.",
    f"Table 1 query: {table_1_url}",
    f"Table 1a query: {table_1a_url}",
    "",
    "Representative-pair methods:",
    method_counts,
    "",
    "Columns and dtypes:",
    routes.dtypes.astype(str).rename("dtype").to_string(),
    "",
    "First 10 rows:",
    routes.head(10).to_string(index=False),
]
CODEBOOK_PATH.write_text("\n".join(codebook_lines) + "\n", encoding="utf-8")
