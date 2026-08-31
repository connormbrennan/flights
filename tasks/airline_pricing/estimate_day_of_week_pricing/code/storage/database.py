# Purpose: maintain deduplicated daily Parquet partitions and query clean fare views.
# Inputs: parsed fare records from scraper/google_flights.py.
# Outputs: output/raw_fares/year=YYYY/month=MM/scrape_date=YYYY-MM-DD/fares.parquet.
# Run: called by cli.py --run-once; storage tests use a temporary raw_fares directory.

import hashlib
from pathlib import Path

import duckdb
import pandas as pd


RAW_COLUMNS = [
    "record_key",
    "scrape_timestamp_utc",
    "scrape_date",
    "scrape_dow",
    "origin",
    "destination",
    "city_pair_rank",
    "origin_city",
    "destination_city",
    "bts_year",
    "bts_quarter",
    "city_pair_passengers_per_day",
    "representative_pair_method",
    "departure_date",
    "departure_dow",
    "target_week_id",
    "lead_days",
    "carrier_name",
    "flight_numbers",
    "departure_time",
    "arrival_time",
    "duration_minutes",
    "fare_usd",
    "fare_category",
]

TEXT_COLUMNS = [
    "record_key",
    "scrape_timestamp_utc",
    "scrape_date",
    "scrape_dow",
    "origin",
    "destination",
    "origin_city",
    "destination_city",
    "representative_pair_method",
    "departure_date",
    "departure_dow",
    "target_week_id",
    "carrier_name",
    "flight_numbers",
    "departure_time",
    "arrival_time",
    "fare_category",
]
INTEGER_COLUMNS = ["city_pair_rank", "bts_year", "bts_quarter", "lead_days", "duration_minutes"]
FLOAT_COLUMNS = ["city_pair_passengers_per_day", "fare_usd"]


def make_record_key(record):
    # This is exactly the user-specified same-day rerun key; blanks remain explicit.
    key_fields = [
        "scrape_date",
        "origin",
        "destination",
        "departure_date",
        "carrier_name",
        "departure_time",
    ]
    key_text = "|".join(str(record.get(field) or "") for field in key_fields)
    return hashlib.sha256(key_text.encode("utf-8")).hexdigest()


def prepare_records(records):
    prepared_records = []
    for record in records:
        prepared = dict(record)
        if not prepared.get("record_key"):
            prepared["record_key"] = make_record_key(prepared)
        prepared_records.append(prepared)

    frame = pd.DataFrame(prepared_records).reindex(columns=RAW_COLUMNS)
    for column in TEXT_COLUMNS:
        frame[column] = frame[column].astype("string")
    for column in INTEGER_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("Int64")
    for column in FLOAT_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    return frame


def parquet_partition_path(raw_fares_dir, scrape_date):
    scrape_timestamp = pd.Timestamp(scrape_date)
    return (
        Path(raw_fares_dir)
        / f"year={scrape_timestamp.year:04d}"
        / f"month={scrape_timestamp.month:02d}"
        / f"scrape_date={scrape_timestamp.date().isoformat()}"
        / "fares.parquet"
    )


def write_parquet(frame, output_path):
    # Write a temporary compressed file first so an interrupted rerun keeps the old partition.
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_name("fares.pending.parquet")
    connection = duckdb.connect()
    connection.register("frame_to_write", frame)
    safe_temporary_path = str(temporary_path).replace("'", "''")
    connection.execute(
        f"COPY frame_to_write TO '{safe_temporary_path}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    connection.close()
    temporary_path.replace(output_path)


def write_partition_codebook(frame, parquet_path):
    codebook_path = Path(str(parquet_path) + "_codebook.txt")
    lines = [
        f"{Path(parquet_path).name} codebook",
        "",
        f"Rows: {len(frame)}",
        f"Columns: {len(frame.columns)}",
        f"Scrape-date coverage: {frame['scrape_date'].min()} to {frame['scrape_date'].max()}",
        f"Departure-date coverage: {frame['departure_date'].min()} to {frame['departure_date'].max()}",
        "Filters: one-way, economy, USD, max_stops=0, and one-leg fast-flights results only.",
        "Deduplication key: scrape_date, origin, destination, departure_date, carrier_name, "
        "departure_time.",
        "Compression: Zstandard.",
        "",
        "Columns and dtypes:",
        frame.dtypes.astype(str).rename("dtype").to_string(),
        "",
        "First 10 rows:",
        frame.head(10).to_string(index=False),
    ]
    codebook_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def connect_database(raw_fares_dir):
    # DuckDB is an in-memory query engine here; the durable source of truth is Parquet.
    raw_fares_dir = Path(raw_fares_dir)
    parquet_files = sorted(raw_fares_dir.glob("year=*/month=*/scrape_date=*/fares.parquet"))
    connection = duckdb.connect()
    if parquet_files:
        connection.from_parquet(
            [str(path) for path in parquet_files],
            union_by_name=True,
            hive_partitioning=False,
        ).create_view("raw_fares")
    else:
        connection.execute(
            """
            CREATE TABLE raw_fares (
                record_key VARCHAR,
                scrape_timestamp_utc VARCHAR,
                scrape_date VARCHAR,
                scrape_dow VARCHAR,
                origin VARCHAR,
                destination VARCHAR,
                city_pair_rank INTEGER,
                origin_city VARCHAR,
                destination_city VARCHAR,
                bts_year INTEGER,
                bts_quarter INTEGER,
                city_pair_passengers_per_day DOUBLE,
                representative_pair_method VARCHAR,
                departure_date VARCHAR,
                departure_dow VARCHAR,
                target_week_id VARCHAR,
                lead_days INTEGER,
                carrier_name VARCHAR,
                flight_numbers VARCHAR,
                departure_time VARCHAR,
                arrival_time VARCHAR,
                duration_minutes INTEGER,
                fare_usd DOUBLE,
                fare_category VARCHAR
            )
            """
        )

    connection.execute(
        """
        CREATE VIEW clean_daily_min_fares AS
        WITH ranked AS (
            SELECT
                *,
                COUNT(*) OVER (
                    PARTITION BY scrape_date, origin, destination, departure_date, carrier_name
                ) AS observed_flights,
                ROW_NUMBER() OVER (
                    PARTITION BY scrape_date, origin, destination, departure_date, carrier_name
                    ORDER BY fare_usd, departure_time, record_key
                ) AS price_rank
            FROM raw_fares
            WHERE fare_usd > 0 AND lead_days >= 0
        )
        SELECT
            scrape_timestamp_utc, scrape_date, scrape_dow, origin, destination,
            city_pair_rank, origin_city, destination_city, bts_year, bts_quarter,
            city_pair_passengers_per_day, representative_pair_method,
            departure_date, departure_dow, target_week_id, lead_days, carrier_name,
            flight_numbers, departure_time, arrival_time, duration_minutes,
            fare_usd, fare_category, observed_flights
        FROM ranked
        WHERE price_rank = 1
        """
    )
    connection.execute(
        """
        CREATE VIEW clean_carrier_average_fares AS
        SELECT
            MAX(scrape_timestamp_utc) AS scrape_timestamp_utc,
            scrape_date,
            ANY_VALUE(scrape_dow) AS scrape_dow,
            origin,
            destination,
            ANY_VALUE(city_pair_rank) AS city_pair_rank,
            ANY_VALUE(origin_city) AS origin_city,
            ANY_VALUE(destination_city) AS destination_city,
            ANY_VALUE(bts_year) AS bts_year,
            ANY_VALUE(bts_quarter) AS bts_quarter,
            ANY_VALUE(city_pair_passengers_per_day) AS city_pair_passengers_per_day,
            ANY_VALUE(representative_pair_method) AS representative_pair_method,
            departure_date,
            ANY_VALUE(departure_dow) AS departure_dow,
            ANY_VALUE(target_week_id) AS target_week_id,
            ANY_VALUE(lead_days) AS lead_days,
            carrier_name,
            AVG(fare_usd) AS fare_usd,
            COUNT(*) AS observed_flights
        FROM raw_fares
        WHERE fare_usd > 0 AND lead_days >= 0
        GROUP BY scrape_date, origin, destination, departure_date, carrier_name
        """
    )
    return connection


def write_dataset_manifest(raw_fares_dir, manifest_path):
    raw_fares_dir = Path(raw_fares_dir)
    parquet_files = sorted(raw_fares_dir.glob("year=*/month=*/scrape_date=*/fares.parquet"))
    connection = connect_database(raw_fares_dir)
    row_count = connection.execute("SELECT COUNT(*) FROM raw_fares").fetchone()[0]
    coverage = connection.execute(
        "SELECT MIN(scrape_date), MAX(scrape_date), MIN(departure_date), MAX(departure_date) "
        "FROM raw_fares"
    ).fetchone()
    connection.close()
    lines = [
        "raw_fares Parquet dataset manifest",
        "",
        f"Parquet files: {len(parquet_files)}",
        f"Rows: {row_count}",
        f"Scrape-date coverage: {coverage[0]} to {coverage[1]}",
        f"Departure-date coverage: {coverage[2]} to {coverage[3]}",
        "Partitioning: year/month/scrape_date, one fares.parquet file per UTC scrape date.",
        "Compression: Zstandard.",
        "",
        "Files:",
    ]
    lines.extend(str(path.relative_to(raw_fares_dir.parent)) for path in parquet_files)
    Path(manifest_path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def upsert_records(raw_fares_dir, records, manifest_path=None):
    if not records:
        return 0

    incoming = prepare_records(records)
    incoming = (
        incoming.sort_values(
            ["record_key", "fare_usd", "arrival_time", "flight_numbers"],
            na_position="last",
        )
        .drop_duplicates("record_key", keep="first")
        .reset_index(drop=True)
    )

    saved_rows = 0
    for scrape_date, daily_incoming in incoming.groupby("scrape_date", sort=True):
        partition_path = parquet_partition_path(raw_fares_dir, scrape_date)
        if partition_path.exists():
            connection = duckdb.connect()
            existing = connection.execute(
                "SELECT * FROM read_parquet(?, hive_partitioning=false)",
                [str(partition_path)],
            ).fetchdf()
            connection.close()
            existing = prepare_records(existing.to_dict("records"))
        else:
            existing = pd.DataFrame(columns=RAW_COLUMNS)

        # Incoming rows appear second, so a same-date rerun updates the prior key.
        daily_incoming = daily_incoming.copy()
        if existing.empty:
            combined = daily_incoming
        else:
            existing["_incoming"] = 0
            daily_incoming["_incoming"] = 1
            combined = pd.concat([existing, daily_incoming], ignore_index=True)
            combined = (
                combined.sort_values(["record_key", "_incoming"])
                .drop_duplicates("record_key", keep="last")
                .drop(columns="_incoming")
            )
        combined = (
            combined.sort_values(
                [
                    "scrape_date",
                    "city_pair_rank",
                    "origin",
                    "destination",
                    "departure_date",
                    "carrier_name",
                    "departure_time",
                ],
                na_position="last",
            )
            .reset_index(drop=True)
        )
        combined = prepare_records(combined.to_dict("records"))
        write_parquet(combined, partition_path)
        write_partition_codebook(combined, partition_path)
        saved_rows += len(daily_incoming)

    if manifest_path is not None:
        write_dataset_manifest(raw_fares_dir, manifest_path)
    return saved_rows


def load_analysis_panel(connection):
    # Stack the entry-price and within-carrier average estimands in one tidy panel.
    return connection.execute(
        """
        SELECT
            'daily_minimum' AS aggregation_type,
            scrape_date, scrape_dow, origin, destination, city_pair_rank,
            origin_city, destination_city, bts_year, bts_quarter,
            city_pair_passengers_per_day, representative_pair_method,
            departure_date, departure_dow, target_week_id, lead_days, carrier_name,
            fare_usd, observed_flights
        FROM clean_daily_min_fares
        UNION ALL
        SELECT
            'carrier_average' AS aggregation_type,
            scrape_date, scrape_dow, origin, destination, city_pair_rank,
            origin_city, destination_city, bts_year, bts_quarter,
            city_pair_passengers_per_day, representative_pair_method,
            departure_date, departure_dow, target_week_id, lead_days, carrier_name,
            fare_usd, observed_flights
        FROM clean_carrier_average_fares
        ORDER BY aggregation_type, scrape_date, city_pair_rank, origin, destination,
                 departure_date, carrier_name
        """
    ).fetchdf()
