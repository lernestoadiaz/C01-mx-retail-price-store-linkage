"""C01-T13 · Manual review of store links.

    python src/review_sample.py make    # writes reports/validation/link_review_sample.xlsx
    python src/review_sample.py score   # reads the reviewed file and reports precision

Sample: 100 high-confidence and 30 medium-confidence links, drawn at random
with a fixed seed so the sample is reproducible. The reviewer fills the
`verdict` column with correct / incorrect / unsure.
"""
from __future__ import annotations

import math
import sys

import duckdb
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

import config as C

OUT = C.ROOT / "reports" / "validation" / "link_review_sample.xlsx"
SAMPLE = {"high": 100, "medium": 30}
SEED = 42
VERDICTS = ["correct", "incorrect", "unsure"]


def maps(lat: float, lon: float) -> str:
    return f"https://www.google.com/maps?q={lat:.6f},{lon:.6f}"


def make() -> None:
    con = duckdb.connect()
    df = con.execute(f"""
        SELECT s.store_id, s.link_status, s.store_type, s.chain, s.store_name, s.address AS qqp_address,
               s.municipality, s.state, s.lat AS qqp_lat, s.lon AS qqp_lon,
               d.NOM_ESTAB AS denue_name, d.NOMBRE_ACT AS denue_activity, d.PER_OCU AS denue_staff,
               concat_ws(' ', d.TIPO_VIAL, d.NOM_VIAL, d.NUMERO_EXT, ', ' || d.NOMB_ASENT, ', CP ' || d.COD_POSTAL)
                   AS denue_address,
               d.MUNICIPIO AS denue_municipality, d.lat AS denue_lat, d.lon AS denue_lon,
               s.distance_m, s.name_score, s.address_score, s.score
        FROM '{C.STORES_LINKED.as_posix()}' s
        JOIN '{C.DENUE_CANDIDATES.as_posix()}' d ON d.denue_id = s.denue_id
        WHERE s.link_status IN ('high', 'medium')
        ORDER BY s.store_id
    """).df()
    sample = pd.concat([df[df["link_status"] == k].sample(n, random_state=SEED) for k, n in SAMPLE.items()])
    sample = sample.sample(frac=1, random_state=SEED).reset_index(drop=True)   # mix levels so the reviewer is blind-ish
    sample.insert(0, "review_id", range(1, len(sample) + 1))
    sample["qqp_map"] = [maps(a, b) for a, b in zip(sample["qqp_lat"], sample["qqp_lon"])]
    sample["denue_map"] = [maps(a, b) for a, b in zip(sample["denue_lat"], sample["denue_lon"])]
    sample["verdict"] = ""
    sample["note"] = ""
    cols = ["review_id", "store_type", "chain", "store_name", "qqp_address", "municipality", "state",
            "denue_name", "denue_activity", "denue_address", "denue_municipality", "denue_staff",
            "distance_m", "qqp_map", "denue_map", "verdict", "note",
            "store_id", "link_status", "name_score", "address_score", "score"]   # last 5: hidden while reviewing
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sample[cols].to_excel(OUT, index=False, sheet_name="review")

    wb = load_workbook(OUT)
    ws = wb["review"]
    ws.freeze_panes = "B2"
    widths = {"A": 8, "B": 22, "C": 20, "D": 32, "E": 40, "F": 16, "G": 14, "H": 32, "I": 30, "J": 40,
              "K": 16, "L": 14, "M": 10, "N": 10, "O": 10, "P": 12, "Q": 30}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w
    for col in "RSTUV":                    # hide the model's own answer while reviewing
        ws.column_dimensions[col].hidden = True
    for cell in ws[1]:
        cell.font = Font(bold=True)
    fill = PatternFill("solid", start_color="FFF2CC")
    dv = DataValidation(type="list", formula1='"' + ",".join(VERDICTS) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    for row in range(2, ws.max_row + 1):
        for col in ("N", "O"):
            c = ws[f"{col}{row}"]
            c.hyperlink, c.value, c.font = c.value, "map", Font(color="0563C1", underline="single")
        ws[f"P{row}"].fill = fill
        dv.add(f"P{row}")
        for col in "DEHIJ":
            ws[f"{col}{row}"].alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(OUT)
    print(f"Wrote {len(sample)} links ({SAMPLE}) -> {OUT.relative_to(C.ROOT)}")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def score() -> int:
    df = pd.read_excel(OUT, sheet_name="review")
    df["verdict"] = df["verdict"].astype("string").str.strip().str.lower()
    missing = df["verdict"].isna() | ~df["verdict"].isin(VERDICTS)
    if missing.any():
        print(f"{missing.sum()} rows without a valid verdict (review_id: {df.loc[missing, 'review_id'].tolist()[:15]}...)")
        return 1
    rows = []
    for level, g in df.groupby("link_status"):
        decided = g[g["verdict"] != "unsure"]
        k, n = int((decided["verdict"] == "correct").sum()), len(decided)
        lo, hi = wilson(k, n)
        rows.append({"confidence": level, "reviewed": len(g), "unsure": int((g["verdict"] == "unsure").sum()),
                     "correct": k, "incorrect": n - k, "precision_pct": round(100 * k / n, 1) if n else None,
                     "ci95_low_pct": round(100 * lo, 1), "ci95_high_pct": round(100 * hi, 1)})
    res = pd.DataFrame(rows)
    print(res.to_string(index=False))
    res.to_csv(OUT.with_name("link_review_results.csv"), index=False)
    high = res.loc[res["confidence"] == "high", "precision_pct"]
    ok = not high.empty and high.iloc[0] >= 90
    print(f"\nTarget: precision >= 90 % on high confidence -> {'MET' if ok else 'NOT MET'}")
    return 0 if ok else 2


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "make"
    sys.exit(make() or 0 if action == "make" else score())
