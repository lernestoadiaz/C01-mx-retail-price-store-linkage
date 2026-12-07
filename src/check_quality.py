"""Run the SQL quality checks in src/quality_checks.sql (C01-T12).

Usage (from the case root):  python src/check_quality.py
Exit code 0 when every check passes, 1 otherwise.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys

import duckdb

import config as C

SQL_FILE = Path(__file__).with_name("quality_checks.sql")


def load_checks() -> list[tuple[str, str]]:
    text = SQL_FILE.read_text(encoding="utf-8")
    blocks = re.split(r"^-- name: (\S+)\s*$", text, flags=re.M)[1:]
    return [(blocks[i], blocks[i + 1].strip().rstrip(";")) for i in range(0, len(blocks), 2)]


def run() -> list[dict]:
    paths = {"prices": C.PRICES_CLEAN.as_posix(), "stores": C.STORES_LINKED.as_posix(),
             "qqp_raw": C.QQP_GLOB.as_posix()}
    con = duckdb.connect()
    results = []
    for name, sql in load_checks():
        for key, value in paths.items():
            sql = sql.replace("{" + key + "}", value)
        try:
            passed, detail = con.execute(sql).fetchone()
        except duckdb.Error as e:
            passed, detail = False, f"ERROR {str(e).splitlines()[0]}"
        results.append({"check": name, "passed": bool(passed), "detail": detail})
    return results


if __name__ == "__main__":
    results = run()
    for r in results:
        print(f"[{'PASS' if r['passed'] else 'FAIL'}] {r['check']:45} {r['detail']}")
    failed = sum(not r["passed"] for r in results)
    print(f"\n{len(results) - failed}/{len(results)} checks passed.")
    sys.exit(1 if failed else 0)
