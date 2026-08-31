# Purpose: load shared airline-pricing parameters, ranked routes, and task paths.
# Inputs: ../../../../config/params.yaml and ../input/top_400_city_pairs.parquet.
# Outputs: none.
# Run: imported by the collection and analysis scripts.

from pathlib import Path

import yaml
import duckdb


CODE_DIR = Path(__file__).resolve().parent
TASK_DIR = CODE_DIR.parent
REPO_DIR = TASK_DIR.parents[2]
PARAMS_PATH = REPO_DIR / "config" / "params.yaml"
OUTPUT_DIR = TASK_DIR / "output"
INPUT_DIR = TASK_DIR / "input"
ROUTES_PATH = INPUT_DIR / "top_400_city_pairs.parquet"


def load_airline_params():
    # Keep the YAML file as the single source of truth for reusable choices.
    with PARAMS_PATH.open(encoding="utf-8") as stream:
        params = yaml.safe_load(stream)
    return params["airline_pricing"]


def load_routes():
    # The route table carries BTS rank and city-market provenance into every fare record.
    if not ROUTES_PATH.exists():
        raise FileNotFoundError(
            "Missing input/top_400_city_pairs.parquet; run make collect from the task root"
        )
    connection = duckdb.connect()
    routes = connection.execute(
        "SELECT * FROM read_parquet(?) ORDER BY city_pair_rank", [str(ROUTES_PATH)]
    ).fetchdf()
    connection.close()
    return routes.to_dict("records")
