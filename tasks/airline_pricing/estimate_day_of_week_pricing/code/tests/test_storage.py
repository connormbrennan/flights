from storage.database import connect_database, load_analysis_panel, upsert_records


def sample_record(departure_time="6:00 AM", fare_usd=100.0):
    return {
        "scrape_timestamp_utc": "2026-08-31T03:00:00+00:00",
        "scrape_date": "2026-08-31",
        "scrape_dow": "Mon",
        "origin": "LAX",
        "destination": "BOS",
        "departure_date": "2026-10-26",
        "departure_dow": "Mon",
        "target_week_id": "2026-W44",
        "lead_days": 56,
        "carrier_name": "JetBlue",
        "flight_numbers": "B6420",
        "departure_time": departure_time,
        "arrival_time": "2:30 PM",
        "duration_minutes": 325,
        "fare_usd": fare_usd,
        "fare_category": "Basic Economy",
    }


def test_upsert_replaces_same_deduplication_key(tmp_path):
    raw_fares_dir = tmp_path / "raw_fares"
    upsert_records(raw_fares_dir, [sample_record(fare_usd=100)])
    upsert_records(raw_fares_dir, [sample_record(fare_usd=125)])

    connection = connect_database(raw_fares_dir)
    rows = connection.execute("SELECT COUNT(*), MIN(fare_usd) FROM raw_fares").fetchone()
    connection.close()

    assert rows == (1, 125.0)


def test_same_batch_duplicate_key_keeps_entry_price(tmp_path):
    raw_fares_dir = tmp_path / "raw_fares"
    upsert_records(
        raw_fares_dir,
        [sample_record(fare_usd=140), sample_record(fare_usd=110)],
    )

    connection = connect_database(raw_fares_dir)
    rows = connection.execute("SELECT COUNT(*), MIN(fare_usd) FROM raw_fares").fetchone()
    connection.close()

    assert rows == (1, 110.0)


def test_daily_minimum_and_carrier_average_views(tmp_path):
    raw_fares_dir = tmp_path / "raw_fares"
    upsert_records(
        raw_fares_dir,
        [
            sample_record(departure_time="6:00 AM", fare_usd=100),
            sample_record(departure_time="8:00 AM", fare_usd=200),
        ],
    )

    connection = connect_database(raw_fares_dir)
    panel = load_analysis_panel(connection)
    connection.close()

    minimum = panel.loc[panel["aggregation_type"] == "daily_minimum"].iloc[0]
    average = panel.loc[panel["aggregation_type"] == "carrier_average"].iloc[0]
    assert minimum["fare_usd"] == 100
    assert average["fare_usd"] == 150
    assert minimum["observed_flights"] == 2


def test_storage_writes_partitioned_parquet_and_codebook(tmp_path):
    raw_fares_dir = tmp_path / "raw_fares"
    manifest_path = tmp_path / "raw_fares_manifest.txt"
    upsert_records(raw_fares_dir, [sample_record()], manifest_path)

    partition = (
        raw_fares_dir
        / "year=2026"
        / "month=08"
        / "scrape_date=2026-08-31"
        / "fares.parquet"
    )
    assert partition.is_file()
    assert (partition.parent / "fares.parquet_codebook.txt").is_file()
    assert manifest_path.is_file()
