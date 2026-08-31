# Project

This repository uses a lightweight task-based workflow for economics/finance research.

## Core principles

- Keep exploration in `scratch/`
- Promote stable, reusable work into `tasks/`
- Each production task has:
  - `input/`
  - `code/`
  - `output/`
  - `README.md`
  - `Makefile`
- Use relative paths only
- Keep code simple and inspectable
- Use Make for stable production dependencies
- Keep a running log in `notes/logbook.md`

## Structure

- `config/` — reusable parameters
- `notes/` — logbook, ideas, derivations
- `scratch/` — exploratory notebooks and one-offs
- `tasks/` — production workflow
- `paper/` — manuscript files
- `scripts/` — helper scripts

## Workflow

1. Explore in `scratch/`
2. Promote stable work into `tasks/`
3. Write the task `README.md` first
4. Then the task `Makefile`
5. Then the task script(s)
6. Record important results or decisions in `notes/logbook.md`

## Create a new task

```bash
bash scripts/new_task.sh measurement construct_novelty_index
```

## Create a new workstream

```bash
bash scripts/new_workstream.sh evidence
```

## Current production task

- [Import BTS top city-pair markets](tasks/airline_pricing/import_bts_city_pairs/README.md): reproducible 2025 Q4 top-400 route sample with airport mappings.
- [Estimate day-of-week airline pricing](tasks/airline_pricing/estimate_day_of_week_pricing/README.md): daily Google Flights collection into partitioned Parquet, matched weekly estimators, fixed-effect regressions, and publication figures.
