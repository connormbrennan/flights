SHELL := /bin/bash
PYTHON ?= python3

.PHONY: all clean

PRIMARY_OUTPUT := ../output/top_400_city_pairs.parquet
CODEBOOK := ../output/top_400_city_pairs.parquet_codebook.txt
PARAMS := ../../../../config/params.yaml

all: $(PRIMARY_OUTPUT) $(CODEBOOK)

$(PRIMARY_OUTPUT): main.py $(PARAMS) | ../output
	$(PYTHON) main.py
	test -f $(PRIMARY_OUTPUT)
	test -f $(CODEBOOK)

$(CODEBOOK): $(PRIMARY_OUTPUT)
	test -f $@

../output:
	mkdir -p $@

clean:
	rm -f $(PRIMARY_OUTPUT) $(CODEBOOK)
