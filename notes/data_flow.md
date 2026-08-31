# Data Flow

This provides an overview of the project's data flow.

---

```text
DOT Consumer Airfare Report Tables 1 and 1a
    -> tasks/airline_pricing/import_bts_city_pairs/output/top_400_city_pairs.parquet
    -> estimate_day_of_week_pricing/input/top_400_city_pairs.parquet (symbolic link)
    -> daily fast-flights route-date queries
    -> estimate_day_of_week_pricing/output/raw_fares/year=.../month=.../scrape_date=.../fares.parquet
    -> daily-minimum and carrier-average panels
    -> demeaned estimates, fixed-effect regressions, tables, and figures
```

