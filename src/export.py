"""C01-T11 · Export the Parquet deliverables to CSV or Excel on demand (D-C01-04).

Examples (from the case root):
    python src/export.py stores --format xlsx
    python src/export.py prices --format csv
    python src/export.py prices --format xlsx --state "Jalisco" --chain "Oxxo"

CSV files are UTF-8 with BOM so Excel shows accents correctly.
Excel sheets hold at most 1,048,576 rows: price exports that do not fit stop
with a clear message instead of writing a truncated file.
"""
from __future__ import annotations

import argparse
import sys

import duckdb
import pandas as pd

import config as C

EXPORTS = C.PROCESSED / "exports"


def load(table: str, state: str | None, chain: str | None) -> pd.DataFrame:
    path = (C.PRICES_CLEAN if table == "prices" else C.STORES_LINKED).as_posix()
    where, params = [], []
    if state:
        where.append("state = ?"); params.append(state)
    if chain:
        where.append("chain = ?"); params.append(chain)
    sql = f"SELECT * FROM '{path}'" + (" WHERE " + " AND ".join(where) if where else "")
    con = duckdb.connect()
    n = con.execute(f"SELECT count(*) FROM ({sql})", params).fetchone()[0]
    return con.execute(sql, params).df() if n else pd.DataFrame(), n


def store_summary(df: pd.DataFrame) -> pd.DataFrame:
    return (df.pivot_table(index="store_type", columns="link_status", values="store_id",
                           aggfunc="count", fill_value=0)
              .assign(total=lambda d: d.sum(axis=1)).reset_index())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("table", choices=["prices", "stores"])
    ap.add_argument("--format", choices=["csv", "xlsx"], default="csv")
    ap.add_argument("--state", help="filter by state name as in QQP, e.g. 'Jalisco'")
    ap.add_argument("--chain", help="filter by chain name as in QQP, e.g. 'Oxxo'")
    args = ap.parse_args(argv)

    df, n = load(args.table, args.state, args.chain)
    if n == 0:
        print("No rows match the filters; nothing written.")
        return 1
    if args.format == "xlsx" and n > C.EXCEL_MAX_ROWS:
        print(f"{n:,} rows do not fit in one Excel sheet (max {C.EXCEL_MAX_ROWS:,}). "
              "Use --format csv, or filter with --state / --chain.")
        return 2

    EXPORTS.mkdir(parents=True, exist_ok=True)
    suffix = "".join(f"_{v.lower().replace(' ', '-')}" for v in (args.state, args.chain) if v)
    out = EXPORTS / f"{args.table}{suffix}.{args.format}"
    if args.format == "csv":
        df.to_csv(out, index=False, encoding="utf-8-sig")
    else:
        with pd.ExcelWriter(out, engine="openpyxl") as xl:
            df.to_excel(xl, sheet_name=args.table, index=False)
            if args.table == "stores":
                store_summary(df).to_excel(xl, sheet_name="summary", index=False)
                review = df[df["link_status"].isin(["medium", "no_match"])]
                review.to_excel(xl, sheet_name="to_review", index=False)
    print(f"Wrote {n:,} rows -> {out.relative_to(C.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
