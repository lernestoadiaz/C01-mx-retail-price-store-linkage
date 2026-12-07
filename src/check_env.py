"""Environment check for C01.

Verifies Python and package versions, and that the raw files can be read
with DuckDB. Read-only: it never writes to data/raw/.

Usage (from the case root):  python src/check_env.py
"""
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
QQP_DIR = RAW / "2026-07_qqp"
DENUE_DIR = RAW / "2026-11_denue"
PACKAGES = ["duckdb", "pandas", "pyarrow", "rapidfuzz", "openpyxl", "matplotlib", "notebook", "ipykernel"]


def check_python() -> bool:
    ok = sys.version_info >= (3, 12)
    print(f"[{'OK' if ok else 'FAIL'}] Python {sys.version.split()[0]} (needs >= 3.12)")
    return ok


def check_packages() -> bool:
    ok = True
    for pkg in PACKAGES:
        try:
            print(f"[OK] {pkg} {version(pkg)}")
        except PackageNotFoundError:
            print(f"[FAIL] {pkg} not installed")
            ok = False
    return ok


def check_raw_files() -> bool:
    import duckdb

    qqp = sorted(QQP_DIR.glob("*.csv"))
    denue = sorted(p for p in DENUE_DIR.glob("denue_inegi_*.csv"))
    if len(qqp) != 2 or len(denue) != 5:
        print(f"[FAIL] expected 2 QQP and 5 DENUE files, found {len(qqp)} and {len(denue)}")
        return False

    con = duckdb.connect()
    qqp_glob = (QQP_DIR / "*.csv").as_posix()
    rows = con.execute(f"SELECT count(*) FROM read_csv('{qqp_glob}')").fetchone()[0]
    print(f"[OK] QQP readable: {len(qqp)} files, {rows:,} rows")

    sample = denue[0].as_posix()
    cols = con.execute(
        f"SELECT * FROM read_csv('{sample}', encoding='latin-1') LIMIT 5"
    ).description
    print(f"[OK] DENUE readable (latin-1): {len(denue)} files, {len(cols)} columns in {denue[0].name}")
    return True


if __name__ == "__main__":
    results = [check_python(), check_packages()]
    if results[-1]:
        results.append(check_raw_files())
    print("\nEnvironment ready." if all(results) else "\nFix the items marked FAIL.")
    sys.exit(0 if all(results) else 1)
