# Mexican retail prices × official business directory: cleaning and store linking

**English** · [Español](README.es.md)

> 1.4 million messy price records turned into a clean, unit-comparable price table, with 81 % of stores linked to Mexico's official business directory — 99 % of high-confidence links verified correct by manual review.

![Share of stores linked to the official business directory](assets/link_coverage.png)

*Portfolio project — scenario based on public data.*

## The problem
A retail pricing team monitors competitor prices from Profeco's *Quién es Quién en los Precios* (QQP): about 1,900 stores and 1.4 million prices a month. The data cannot be compared as delivered: package sizes are free text ("Canasta con 6 Botellas de 355 Ml."), some records repeat across catalogs, and nothing says how big each store is or what it really does. The team needs a clean price table with price per kg, litre or piece, and every store linked to INEGI's business directory (DENUE) to know its activity and size — with a confidence level for each link and a process they can rerun every month.

## The result
- **1,410,532 raw rows → 1,390,200 clean records**, with 20,332 duplicates collapsed and nothing deleted silently: conflicts and outliers are flagged, not removed.
- **99.97 % of rows with a standardized quantity** (g, ml or pieces) and a unit price; only 409 rows could not be parsed, each with its reason.
- **1,383 of 1,705 eligible stores (81.1 %) linked to DENUE**; a manual review of 130 random links found **99.0 % precision on high confidence** (95 % interval 94.5–99.8 %).
- Deliverables: `prices_clean.parquet`, `stores_linked.parquet`, CSV/Excel export on demand, a [quality report](reports/quality_report.md) and 15 SQL quality checks.

## Key findings
1. **Same product, very different price.** A 10-tablet box of Agrifen ranged from 19.90 to 68.00 MXN across 61 chains, and a kilo of corn tortillas from 11 to 35 MXN — comparisons only become possible once quantities are standardized.
2. **The sources disagreed in ways that break a naive join.** DENUE mixes two text encodings (35 lines); four states have different names in each source; one store had its latitude sign flipped; 45 % of QQP stores sit under generic labels such as "Tortillerías Tradicionales".
3. **Linking works best for chains and is hardest for independent shops.** Convenience and department stores reached 92 %, uniform shops 65 % — independent businesses change names and addresses more often than chains.

---

## Data
| | Prices | Business directory |
|---|---|---|
| Source | [Profeco — *Quién es Quién en los Precios* 2026](https://www.datos.gob.mx/dataset/programa_quien_es_quien_precios_2026) (datos.gob.mx) | [INEGI — *Directorio Estadístico Nacional de Unidades Económicas* (DENUE)](https://inegi.org.mx/app/descarga/) |
| License | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | INEGI free-use terms: *Fuente: INEGI, DENUE* |
| Edition / downloaded | July 2026, downloaded 2026-12-01 | Edition 2026-11 (data dictionary dated 2026-11-25), downloaded 2026-12-03 |
| Size | 1,410,532 rows · 445 MB · 2 CSV files | 3,226,286 rows · 1.8 GB · 5 CSV files (manufacturing 31–33 and retail 46) |

Raw files are larger than GitHub allows, so they are not in the repository. Download them from the sources above into `data/raw/2026-07_qqp/` and `data/raw/2026-11_denue/`. A ready-to-use sample is in `data/sample/` (full store master and every price for one state); the full outputs are attached to the GitHub Release.

DENUE was transformed for this project (encoding repair, filtering, linking); it is not an official INEGI product. Phone numbers, e-mails and websites are dropped at the first step and never reach any output.

## Process
1. **Diagnosis** — profiled both sources with SQL ([QQP](notebooks/01_profile_qqp.ipynb), [DENUE](notebooks/02_profile_denue.ipynb)): duplicates, conflicting prices, outliers, 3,163 free-text presentations, mixed encoding, state-name mismatches.
2. **Design** — cleaning rules that flag instead of delete; a parser for presentations (multipacks multiplied out, medicine doses ignored, durable goods priced per item); linking by distance (≤ 300 m), compatible activity code, name and address, with high / medium confidence levels.
3. **Build** — one command runs the whole pipeline: DuckDB for ingestion and joins over millions of rows, pandas and RapidFuzz for text normalization and fuzzy matching, Parquet outputs, CSV/Excel export that respects Excel's row limit.
4. **Validation** — 15 SQL checks, all passing; a blind manual review of 130 links; a from-scratch rebuild in a fresh environment with identical results. The three wrong links found are documented in the report, not tuned away.

## Tools
Python · DuckDB (SQL) · pandas · RapidFuzz · PyArrow (Parquet) · openpyxl · matplotlib · Jupyter

## Project structure
```
data/
  raw/         original data (never modified; not in the repo)
  processed/   output data (Parquet; staging in processed/_staging)
  sample/      store master + one state of prices, as CSV
notebooks/     profiling of each source
src/           pipeline, quality checks, export, report
reports/       quality report and manual-review results
assets/        charts
```

## How to run
```bash
git clone https://github.com/lernestoadiaz/C01-mx-retail-price-store-linkage.git
cd C01-mx-retail-price-store-linkage
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python src/check_env.py              # checks Python, packages and raw files
python src/pipeline.py --rebuild     # data/raw -> data/processed (~30 s)
python src/check_quality.py          # 15 SQL checks
python src/export.py stores --format xlsx
python src/export.py prices --format csv --state "Jalisco"
python src/make_report.py            # report, charts and sample
```
Outputs: `data/processed/prices_clean.parquet`, `data/processed/stores_linked.parquet` and `data/processed/exports/`. Requires Python 3.12 or newer.

## License
Code: [MIT](LICENSE). Data: see the source licenses in [Data](#data); derived data keep those terms.

## About
Luis Acosta — Data & BI Analyst.
