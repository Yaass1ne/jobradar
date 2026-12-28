# Warehouse

`raw.job_postings` (untouched API data, one partition per day) -> `stg_*` views (typed columns,
one per source) -> `job_postings` table (one row per post, located and scoped).

## dbt: why and how

- dbt turns `select` statements into tables and views. You write the query, it writes the DDL.
- `ref()` and `source()` link models, so dbt knows the build order and can draw the lineage.
- Tests are declared next to the columns (`_marts.yml`); `dbt build` stops if one fails.
- `seeds/locations.csv` is a small lookup table kept in git: place name -> country and region.
- `dbt docs generate` then `dbt docs serve` opens a browsable catalogue.

## Run

See [docs/gcp-setup.md](../docs/gcp-setup.md) for the one-time setup, then:

```
cd warehouse/dbt
uv run --group dbt dbt build --profiles-dir .
```
