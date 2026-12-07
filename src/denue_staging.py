"""Build a UTF-8 staging copy of DENUE (INEGI) for the C01 pipeline.

The DENUE CSVs are declared Latin-1, but a few lines contain UTF-8 byte
sequences (e.g. "Ã\x81LVARO" instead of "ÁLVARO"). DuckDB's strict Latin-1
reader rejects those files, so this step:

1. reads each raw file as Latin-1,
2. repairs embedded UTF-8 sequences (mojibake) line by line,
3. writes a UTF-8 copy and a single Parquet file without contact columns
   (phone, email, website are never carried into outputs).

Raw files are only read; nothing in data/raw/ is modified (ESP-DATOS-01).

Usage (from the case root):  python src/denue_staging.py
"""
from __future__ import annotations

from pathlib import Path
import re

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "2026-11_denue"
STAGING = ROOT / "data" / "processed" / "_staging"
UTF8_DIR = STAGING / "denue_utf8"
PARQUET = STAGING / "denue.parquet"
CONTACT_COLUMNS = ("TELEFONO", "CORREOELEC", "WWW")

# A UTF-8 two-byte sequence read as Latin-1 shows up as Â/Ã + a char in U+0080–U+00BF
MOJIBAKE = re.compile("[ÂÃ][\u0080-¿]")


def _repair(match: re.Match) -> str:
    return match.group().encode("latin-1").decode("utf-8")


def transcode(src: Path, dst: Path) -> dict:
    """Copy one Latin-1 file to UTF-8, repairing embedded UTF-8 sequences."""
    lines = repaired_lines = repaired_sequences = 0
    with open(src, encoding="latin-1", newline="") as fin, open(dst, "w", encoding="utf-8", newline="") as fout:
        for line in fin:
            lines += 1
            if MOJIBAKE.search(line):
                line, n = MOJIBAKE.subn(_repair, line)
                repaired_lines += 1
                repaired_sequences += n
            fout.write(line)
    return {"file": src.name, "lines": lines - 1, "repaired_lines": repaired_lines,
            "repaired_sequences": repaired_sequences}


def build(force: bool = False) -> list[dict]:
    """Create the UTF-8 copies and the Parquet file. Returns repair stats per file."""
    sources = sorted(RAW_DIR.glob("denue_inegi_*.csv"))
    if not sources:
        raise FileNotFoundError(f"No DENUE files in {RAW_DIR}")
    UTF8_DIR.mkdir(parents=True, exist_ok=True)

    stats = []
    for src in sources:
        stats.append(transcode(src, UTF8_DIR / src.name))

    if force or not PARQUET.exists():
        con = duckdb.connect()
        pattern = (UTF8_DIR / "denue_inegi_*.csv").as_posix()
        con.execute(f"""
            COPY (
                SELECT * EXCLUDE ({', '.join(CONTACT_COLUMNS)}, filename),
                       regexp_extract(filename, '[^/\\\\]+$') AS source_file
                FROM read_csv('{pattern}', all_varchar = true, filename = true)
            ) TO '{PARQUET.as_posix()}' (FORMAT parquet)
        """)
        con.close()
    return stats


if __name__ == "__main__":
    for s in build(force=True):
        print(s)
    print(f"Parquet: {PARQUET.relative_to(ROOT)}")
