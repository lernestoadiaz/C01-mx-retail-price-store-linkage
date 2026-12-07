"""C01-T09 · Price cleaning and presentation parsing -> prices_clean.parquet.

Rules (D-C01-08, D-C01-09). Nothing is deleted: every rule adds a flag.
- price_conflict: same store, product, presentation, brand and date with >1 price
- outlier_flag: price outside 1/3-3x the median of the same product + presentation
  (groups with >= 5 rows); 'insufficient_group' otherwise
- quantity / unit / parse_status from parse_presentation.parse()
- unit_price: MXN per kg (g), per litre (ml) or per piece (pza)
"""
from __future__ import annotations

import duckdb
import pandas as pd

import config as C
from parse_presentation import parse


def parse_catalog(con: duckdb.DuckDBPyConnection) -> None:
    """Parse each distinct (presentacion, catalogs) once and register it as a table."""
    distinct = con.execute(f"""
        SELECT DISTINCT presentacion, array_to_string(catalogs, ' | ') AS catalog
        FROM '{C.QQP_STAGING.as_posix()}'
    """).df()
    parsed = [parse(p, c) for p, c in zip(distinct["presentacion"], distinct["catalog"])]
    distinct["quantity"] = [p.quantity for p in parsed]
    distinct["unit"] = [p.unit for p in parsed]
    distinct["parse_status"] = [p.status for p in parsed]
    distinct["parse_rule"] = [p.rule for p in parsed]
    con.register("parsed_presentations", distinct)


def build(con: duckdb.DuckDBPyConnection) -> dict:
    parse_catalog(con)
    con.execute(f"""
        COPY (
        WITH base AS (
            SELECT q.*, p.quantity, p.unit, p.parse_status, p.parse_rule
            FROM '{C.QQP_STAGING.as_posix()}' q
            LEFT JOIN parsed_presentations p
              ON p.presentacion = q.presentacion AND p.catalog = array_to_string(q.catalogs, ' | ')
        ),
        stats AS (
            SELECT *,
                   count(DISTINCT precio) OVER (PARTITION BY store_id, producto, presentacion, marca, fecha_registro) > 1
                       AS price_conflict,
                   median(precio) OVER (PARTITION BY producto, presentacion) AS group_median_price,
                   count(*)       OVER (PARTITION BY producto, presentacion) AS group_rows
            FROM base
        )
        SELECT price_id, store_id, fecha_registro AS date,
               cadena_comercial AS chain, giro AS store_type, nombre_comercial AS store_name,
               estado AS state, municipio AS municipality,
               producto AS product, presentacion AS presentation, marca AS brand, categoria AS category,
               array_to_string(catalogs, ' | ') AS catalogs,
               precio AS price,
               quantity, unit, parse_status, parse_rule,
               CASE unit WHEN 'g'  THEN round(precio / quantity * 1000, 4)
                         WHEN 'ml' THEN round(precio / quantity * 1000, 4)
                         WHEN 'pza' THEN round(precio / quantity, 4) END AS unit_price,
               CASE unit WHEN 'g' THEN 'MXN/kg' WHEN 'ml' THEN 'MXN/L' WHEN 'pza' THEN 'MXN/piece' END
                   AS unit_price_basis,
               price_conflict,
               group_median_price,
               CASE WHEN group_rows < {C.OUTLIER_MIN_GROUP}              THEN 'insufficient_group'
                    WHEN precio > {C.OUTLIER_HIGH} * group_median_price  THEN 'high'
                    WHEN precio < {C.OUTLIER_LOW} * group_median_price   THEN 'low'
                    ELSE 'ok' END AS outlier_flag
        FROM stats
        ORDER BY price_id
        ) TO '{C.PRICES_CLEAN.as_posix()}' (FORMAT parquet)
    """)
    return con.execute(f"""
        SELECT count(*) AS rows,
               count(DISTINCT price_id) AS distinct_price_id,
               round(100 * avg((parse_status IN ('parsed', 'item'))::INT), 2) AS pct_standardized,
               count(*) FILTER (parse_status = 'unparsed') AS unparsed_rows,
               count(*) FILTER (price_conflict) AS conflict_rows,
               count(*) FILTER (outlier_flag = 'high') AS outlier_high,
               count(*) FILTER (outlier_flag = 'low') AS outlier_low,
               count(*) FILTER (outlier_flag = 'insufficient_group') AS outlier_unchecked
        FROM '{C.PRICES_CLEAN.as_posix()}'
    """).df().iloc[0].to_dict()


if __name__ == "__main__":
    print(build(duckdb.connect()))
