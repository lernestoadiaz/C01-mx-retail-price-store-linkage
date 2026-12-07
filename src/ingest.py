"""C01-T08 · Ingestion: raw CSV -> staging Parquet (DuckDB).

- QQP: reads both July files, collapses rows that differ only in `catalogo`
  into one row with the list of catalogs (D-C01-08), adds a stable store_id.
- DENUE: from the UTF-8 staging Parquet (denue_staging.py), keeps only units
  whose activity code is compatible with a QQP store type (D-C01-10).
"""
from __future__ import annotations

import duckdb

import config as C
import denue_staging


def build_qqp(con: duckdb.DuckDBPyConnection) -> dict:
    C.STAGING.mkdir(parents=True, exist_ok=True)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE qqp_raw AS
        SELECT * FROM read_csv('{C.QQP_GLOB.as_posix()}')
    """)
    raw_rows = con.execute("SELECT count(*) FROM qqp_raw").fetchone()[0]

    # One row per record; catalogs that listed the same record are kept as a sorted list
    con.execute("""
        CREATE OR REPLACE TEMP TABLE qqp_collapsed AS
        SELECT * EXCLUDE (catalogo),
               list_sort(list(DISTINCT catalogo)) AS catalogs
        FROM qqp_raw
        GROUP BY ALL
    """)
    # Stable store key: same chain + store name + address -> same id
    con.execute("""
        CREATE OR REPLACE TEMP TABLE store_keys AS
        SELECT row_number() OVER (ORDER BY cadena_comercial, nombre_comercial, direccion) AS store_id,
               cadena_comercial, nombre_comercial, direccion
        FROM (SELECT DISTINCT cadena_comercial, nombre_comercial, direccion FROM qqp_collapsed)
    """)
    con.execute(f"""
        COPY (
            SELECT row_number() OVER (ORDER BY q.fecha_registro, k.store_id, q.producto, q.presentacion, q.marca, q.precio)
                       AS price_id,
                   k.store_id, q.*
            FROM qqp_collapsed q
            JOIN store_keys k USING (cadena_comercial, nombre_comercial, direccion)
        ) TO '{C.QQP_STAGING.as_posix()}' (FORMAT parquet)
    """)
    rows = con.execute(f"SELECT count(*) FROM '{C.QQP_STAGING.as_posix()}'").fetchone()[0]
    return {"qqp_raw_rows": raw_rows, "qqp_rows_after_collapse": rows,
            "collapsed_catalog_duplicates": raw_rows - rows}


def build_denue(con: duckdb.DuckDBPyConnection, rebuild_staging: bool = False) -> dict:
    if rebuild_staging or not C.DENUE_STAGING.exists():
        denue_staging.build(force=True)
    codes = sorted({c for v in C.SCIAN_BY_STORE_TYPE.values() for c in v})
    con.execute(f"""
        COPY (
            SELECT ID AS denue_id, NOM_ESTAB, RAZ_SOCIAL, CODIGO_ACT, NOMBRE_ACT, PER_OCU,
                   TIPO_VIAL, NOM_VIAL, NUMERO_EXT, NOMB_ASENT, COD_POSTAL,
                   CVE_ENT, ENTIDAD, CVE_MUN, MUNICIPIO,
                   CAST(LATITUD AS DOUBLE) AS lat, CAST(LONGITUD AS DOUBLE) AS lon
            FROM '{C.DENUE_STAGING.as_posix()}'
            WHERE CODIGO_ACT IN ({', '.join(repr(c) for c in codes)})
        ) TO '{C.DENUE_CANDIDATES.as_posix()}' (FORMAT parquet)
    """)
    n = con.execute(f"SELECT count(*) FROM '{C.DENUE_CANDIDATES.as_posix()}'").fetchone()[0]
    return {"denue_candidate_units": n, "activity_codes": len(codes)}


if __name__ == "__main__":
    con = duckdb.connect()
    print(build_qqp(con))
    print(build_denue(con))
