# Purpose: construct matched seven-day fare profiles and weekly demeaned estimators.
# Inputs: clean daily-minimum and carrier-average views over raw-fare Parquets.
# Outputs: panel Parquets, codebooks, and table1_demeaned_summary.csv.
# Run: called by cli.py --analyze.

from pathlib import Path
from statistics import NormalDist

import duckdb
import numpy as np
import pandas as pd

from storage.database import connect_database, load_analysis_panel


def assign_carrier_categories(frame, carrier_categories):
    category_map = {}
    for category_details in carrier_categories.values():
        for carrier in category_details["carriers"]:
            category_map[carrier] = category_details["label"]
    result = frame.copy()
    result["carrier_category"] = result["carrier_name"].map(category_map).fillna("Other/Unclassified")
    return result


def prepare_demeaned_panel(panel, params):
    analysis_params = params["analysis"]
    day_order = analysis_params["departure_day_order"]
    minimum_days = analysis_params["minimum_departure_days_per_panel"]

    panel = panel.loc[panel["fare_usd"].notna() & (panel["fare_usd"] > 0)].copy()
    panel["route_id"] = panel["origin"] + "-" + panel["destination"]

    # Purchase date belongs in the demeaning cell so the seven prices are truly simultaneous.
    demeaning_keys = [
        "aggregation_type",
        "scrape_date",
        "route_id",
        "carrier_name",
        "target_week_id",
    ]
    observed_days = panel.groupby(demeaning_keys, observed=True)["departure_dow"].transform("nunique")
    panel = panel.loc[observed_days >= minimum_days].copy()
    if panel.empty:
        raise ValueError(
            f"No panels contain at least {minimum_days} departure days; collect more complete data first"
        )

    panel["log_fare"] = np.log(panel["fare_usd"])
    panel["weekly_mean_fare"] = panel.groupby(demeaning_keys, observed=True)["fare_usd"].transform("mean")
    panel["weekly_mean_log_fare"] = panel.groupby(demeaning_keys, observed=True)["log_fare"].transform("mean")
    panel["demeaned_fare_usd"] = panel["fare_usd"] - panel["weekly_mean_fare"]
    panel["demeaned_log_fare"] = panel["log_fare"] - panel["weekly_mean_log_fare"]

    # Convert the log deviation from the weekly geometric mean into an exact percentage.
    panel["demeaned_percent"] = 100 * (np.exp(panel["demeaned_log_fare"]) - 1)
    panel["departure_dow"] = pd.Categorical(panel["departure_dow"], categories=day_order, ordered=True)
    panel["scrape_dow"] = pd.Categorical(panel["scrape_dow"], categories=day_order, ordered=True)
    panel["demeaning_panel_id"] = panel[demeaning_keys].astype(str).agg("|".join, axis=1)

    # The regression FE omits purchase date and absorbs route-carrier-target-week levels.
    fixed_effect_keys = ["aggregation_type", "route_id", "carrier_name", "target_week_id"]
    panel["carrier_week_id"] = panel[fixed_effect_keys].astype(str).agg("|".join, axis=1)
    return assign_carrier_categories(panel, params["carrier_categories"])


def clustered_mean_statistics(values, clusters, confidence_level):
    data = pd.DataFrame({"value": values, "cluster": clusters}).dropna()
    sample_size = len(data)
    mean_value = data["value"].mean()
    median_value = data["value"].median()
    cluster_count = data["cluster"].nunique()

    if cluster_count >= 2:
        residuals = data["value"] - mean_value
        cluster_scores = residuals.groupby(data["cluster"]).sum()
        variance = (cluster_count / (cluster_count - 1)) * (cluster_scores.pow(2).sum() / sample_size**2)
        standard_error = np.sqrt(variance)
    elif sample_size >= 2:
        standard_error = data["value"].std(ddof=1) / np.sqrt(sample_size)
    else:
        standard_error = np.nan

    critical_value = NormalDist().inv_cdf(0.5 + confidence_level / 2)
    return {
        "mean": mean_value,
        "median": median_value,
        "standard_error": standard_error,
        "ci_lower": mean_value - critical_value * standard_error,
        "ci_upper": mean_value + critical_value * standard_error,
        "observations": sample_size,
        "clusters": cluster_count,
    }


def summarize_demeaned_panel(panel, group_columns, params):
    confidence_level = params["analysis"]["confidence_level"]
    rows = []
    for group_values, group in panel.groupby(group_columns, observed=True, sort=False):
        if not isinstance(group_values, tuple):
            group_values = (group_values,)
        row = dict(zip(group_columns, group_values))
        dollar_stats = clustered_mean_statistics(
            group["demeaned_fare_usd"],
            group["target_week_id"],
            confidence_level,
        )
        percent_stats = clustered_mean_statistics(
            group["demeaned_percent"],
            group["target_week_id"],
            confidence_level,
        )
        row.update({f"{name}_usd": value for name, value in dollar_stats.items()})
        row.update({f"{name}_percent": value for name, value in percent_stats.items()})
        rows.append(row)
    return pd.DataFrame(rows)


def write_parquet(frame, output_path):
    # DuckDB writes Parquet directly, avoiding a second Parquet-engine dependency.
    output_path = Path(output_path)
    connection = duckdb.connect()
    connection.register("frame_to_write", frame)
    safe_path = str(output_path).replace("'", "''")
    connection.execute(
        f"COPY frame_to_write TO '{safe_path}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    connection.close()


def write_dataframe_codebook(frame, codebook_path, title, filters):
    codebook_path = Path(codebook_path)
    lines = [
        title,
        "",
        f"Rows: {len(frame)}",
        f"Columns: {len(frame.columns)}",
        f"Filters and transformations: {filters}",
        "",
        "Columns and dtypes:",
        frame.dtypes.astype(str).rename("dtype").to_string(),
        "",
        "First 10 rows:",
        frame.head(10).to_string(index=False),
    ]
    if "scrape_date" in frame and len(frame):
        lines.extend(
            [
                "",
                f"Scrape-date coverage: {frame['scrape_date'].min()} to {frame['scrape_date'].max()}",
                f"Departure-date coverage: {frame['departure_date'].min()} to {frame['departure_date'].max()}",
            ]
        )
    codebook_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_demeaned_analysis(raw_fares_dir, output_dir, params):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    connection = connect_database(raw_fares_dir)
    raw_panel = load_analysis_panel(connection)
    connection.close()

    if raw_panel.empty:
        raise ValueError("The raw-fare Parquet dataset is empty; run the collector before analysis")

    demeaned_panel = prepare_demeaned_panel(raw_panel, params)
    summary = summarize_demeaned_panel(
        demeaned_panel,
        ["aggregation_type", "departure_dow"],
        params,
    )
    carrier_summary = summarize_demeaned_panel(
        demeaned_panel.loc[demeaned_panel["carrier_category"] != "Other/Unclassified"],
        ["aggregation_type", "carrier_category", "departure_dow"],
        params,
    )

    write_parquet(raw_panel, output_dir / "fare_panel.parquet")
    write_dataframe_codebook(
        raw_panel,
        output_dir / "fare_panel.parquet_codebook.txt",
        "fare_panel.parquet codebook",
        "Positive displayed fares from daily-minimum and carrier-average views over raw Parquets.",
    )
    write_parquet(demeaned_panel, output_dir / "demeaned_fare_panel.parquet")
    write_dataframe_codebook(
        demeaned_panel,
        output_dir / "demeaned_fare_panel.parquet_codebook.txt",
        "demeaned_fare_panel.parquet codebook",
        "Positive fares; complete seven-day route-carrier-week-purchase-date panels; "
        "arithmetic-mean dollar and geometric-mean percentage demeaning.",
    )
    summary.to_csv(output_dir / "table1_demeaned_summary.csv", index=False)
    carrier_summary.to_csv(output_dir / "table1_carrier_summary.csv", index=False)
    return demeaned_panel, summary, carrier_summary
