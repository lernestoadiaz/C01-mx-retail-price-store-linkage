"""C01 pipeline: data/raw -> data/processed in one command (ESP-REPRO-01).

Usage (from the case root):
    python src/pipeline.py            # reuses the DENUE UTF-8 staging if it exists
    python src/pipeline.py --rebuild  # rebuilds everything from data/raw
"""
from __future__ import annotations

import argparse
import time

import duckdb

import clean_prices
import config as C
import ingest
import link_stores


def run(rebuild: bool = False) -> dict:
    t0 = time.time()
    con = duckdb.connect()
    steps = {}
    steps["ingest_qqp"] = ingest.build_qqp(con)
    steps["ingest_denue"] = ingest.build_denue(con, rebuild_staging=rebuild)
    steps["clean_prices"] = clean_prices.build(con)
    steps["link_stores"] = link_stores.build(con)
    steps["seconds"] = round(time.time() - t0, 1)
    return steps


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="rebuild the DENUE staging from data/raw")
    for step, result in run(ap.parse_args().rebuild).items():
        print(f"{step:14} {result}")
    print(f"Outputs: {C.PRICES_CLEAN.relative_to(C.ROOT)}, {C.STORES_LINKED.relative_to(C.ROOT)}")
