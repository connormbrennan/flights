SHELL := /bin/bash
PYTHON ?= python3

.PHONY: all clean collect test analyze FORCE
.NOTPARALLEL:

PRIMARY_OUTPUT := ../output/demeaned_fare_panel.parquet

SECONDARY_OUTPUTS := \
	../output/fare_panel.parquet \
	../output/fare_panel.parquet_codebook.txt \
	../output/demeaned_fare_panel.parquet_codebook.txt \
	../output/table1_demeaned_summary.csv \
	../output/table1_carrier_summary.csv \
	../output/table2_regression.csv \
	../output/table2_regression.txt \
	../output/table2_regression.tex \
	../output/fig1_weekly_fare_profile.pdf \
	../output/fig1_weekly_fare_profile.pdf_description.txt \
	../output/fig2_carrier_decomposition.pdf \
	../output/fig2_carrier_decomposition.pdf_description.txt \
	../output/fig3_booking_vs_departure_heatmap.pdf \
	../output/fig3_booking_vs_departure_heatmap.pdf_description.txt

OUTPUTS := $(PRIMARY_OUTPUT) $(SECONDARY_OUTPUTS)
ANALYSIS_CODE := cli.py config.py storage/database.py analysis/demeaned_estimator.py analysis/regression.py analysis/plots.py
SCRAPER_CODE := cli.py config.py scraper/google_flights.py scraper/parser.py storage/database.py
PARAMS := ../../../../config/params.yaml
UPSTREAM_ROUTES := ../../import_bts_city_pairs/output/top_400_city_pairs.parquet
ROUTE_INPUT := ../input/top_400_city_pairs.parquet

# Collection is stateful and intentionally does not run from the default target.
all:
	@echo "Use 'make collect', 'make test', or 'make analyze'."

collect: $(SCRAPER_CODE) $(PARAMS) $(ROUTE_INPUT) | ../output
	$(PYTHON) cli.py --run-once
	test -f ../output/raw_fares_manifest.txt
	test -n "$$(find ../output/raw_fares -name fares.parquet -print -quit)"

test:
	$(PYTHON) -m pytest -q tests

analyze: $(OUTPUTS)

../output/raw_fares_manifest.txt:
	@echo "Missing $@. Run 'make collect' first."
	@false

$(PRIMARY_OUTPUT): $(ANALYSIS_CODE) $(PARAMS) ../output/raw_fares_manifest.txt | ../output
	$(PYTHON) cli.py --analyze
	test -f $(PRIMARY_OUTPUT)
	@for file in $(SECONDARY_OUTPUTS); do test -f "$$file"; done

$(SECONDARY_OUTPUTS): $(PRIMARY_OUTPUT)
	test -f $@

FORCE:

$(UPSTREAM_ROUTES): FORCE
	$(MAKE) --no-print-directory -C ../../import_bts_city_pairs
	test -f $@

$(ROUTE_INPUT): $(UPSTREAM_ROUTES) | ../input
	ln -sfn ../../import_bts_city_pairs/output/top_400_city_pairs.parquet $@

../input ../output:
	mkdir -p $@

clean:
	rm -f $(OUTPUTS)
	rm -f $(ROUTE_INPUT)
