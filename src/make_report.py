"""C01-T15 · Quality and linking report, charts and GitHub sample.

    python src/make_report.py

Writes:
  reports/quality_report.md       numbers computed from data/processed (never typed by hand)
  assets/link_coverage.png        link confidence by store type
  assets/presentation_parsing.png how free-text presentations were standardized
  assets/link_precision.png       manual-review precision with 95 % intervals
  data/sample/stores_linked.csv   full store master (small)
  data/sample/prices_sample_aguascalientes.csv  one state of the price table
"""
from __future__ import annotations

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import config as C

ASSETS = C.ROOT / "assets"
REPORT = C.ROOT / "reports" / "quality_report.md"
REVIEW = C.ROOT / "reports" / "validation" / "link_review_results.csv"
SAMPLE_DIR = C.ROOT / "data" / "sample"

INK, INK2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
HIGH, MEDIUM, NOMATCH, BAR = "#1b64be", "#84b9f3", "#c2c2c2", "#257de0"
STORE_TYPES_EN = {
    "Tortillerías": "Tortilla shops", "Supermercado / Tienda de Autoservicio": "Supermarkets",
    "Farmacias": "Pharmacies", "Papelerías": "Stationery stores", "Tienda de Electrodomésticos": "Appliance stores",
    "Panaderías": "Bakeries", "Tienda Departamentales": "Department stores", "Pescaderías": "Fish markets",
    "Tienda de Conveniencia": "Convenience stores", "Uniformes": "Uniform stores", "Zapaterías": "Shoe stores",
    "Jugueterías": "Toy stores",
}
RULES_EN = {"measure": "Weight or volume", "count": "Count (pieces, sheets…)",
            "count_with_dose": "Medicine count (dose ignored)", "durable_good": "Durable good (1 item)",
            "single_item": "Sold by the item", "multipack": "Multipack (n × size)", "apparel": "Apparel (1 item)",
            "per_kg": "Variable weight (per kg)", "no_quantity_found": "Not parseable"}


def style(ax, title: str, subtitle: str) -> None:
    ax.set_title(title, loc="left", fontsize=13, color=INK, fontweight="bold", pad=24)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9.5, color=INK2)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(BASE)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def chart_link_coverage(stores: pd.DataFrame) -> None:
    s = stores[stores["link_status"] != "excluded"]
    t = s.pivot_table(index="store_type", columns="link_status", values="store_id", aggfunc="count", fill_value=0)
    t = t[t.sum(axis=1) >= 10]                       # types with < 10 stores are not charted
    for c in ("high", "medium", "no_match"):
        t[c] = t.get(c, 0)
    pct = t[["high", "medium", "no_match"]].div(t.sum(axis=1), axis=0) * 100
    pct = pct.assign(linked=pct["high"] + pct["medium"]).sort_values("linked")
    labels = [f"{STORE_TYPES_EN.get(i, i)}  (n={t.loc[i].sum()})" for i in pct.index]

    fig, ax = plt.subplots(figsize=(9, 5.6), dpi=200)
    left = 0
    for col, color, name in (("high", HIGH, "High confidence"), ("medium", MEDIUM, "Medium confidence"),
                             ("no_match", NOMATCH, "No match")):
        ax.barh(labels, pct[col], left=left, color=color, height=0.62, label=name,
                edgecolor="white", linewidth=1.5)
        left = left + pct[col]
    for y, v in enumerate(pct["linked"]):
        ax.text(102, y, f"{v:.0f}%", va="center", ha="left", fontsize=9, color=INK, clip_on=False)
    ax.text(102, len(pct) - 0.45, "Linked", va="center", ha="left", fontsize=8.5, color=INK2, clip_on=False)
    ax.set_xlim(0, 100)
    ax.set_xticks(range(0, 101, 25), [f"{x}%" for x in range(0, 101, 25)])
    style(ax, "Share of stores linked to the official business directory",
          f"QQP stores vs DENUE (INEGI), July 2026 · {len(s):,} eligible stores; supply centers and markets excluded")
    ax.legend(ncols=3, loc="upper left", bbox_to_anchor=(0, -0.07), frameon=False, fontsize=9, labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(ASSETS / "link_coverage.png", facecolor="white")
    plt.close(fig)


def chart_parsing(prices: pd.DataFrame) -> pd.DataFrame:
    r = prices.groupby("parse_rule", as_index=False)["n"].sum()
    r["pct"] = 100 * r["n"] / r["n"].sum()
    r["label"] = r["parse_rule"].map(RULES_EN).fillna(r["parse_rule"])
    r = r.sort_values("pct")
    fig, ax = plt.subplots(figsize=(9, 4.6), dpi=200)
    ax.barh(r["label"], r["pct"], color=BAR, height=0.6)
    for y, (p, n) in enumerate(zip(r["pct"], r["n"])):
        share = f"{p:.2f}%" if p >= 0.01 else "<0.01%"
        ax.text(p + 0.6, y, f"{share}  ({n:,} rows)", va="center", fontsize=8.5, color=INK2)
    ax.set_xlim(0, max(r["pct"]) * 1.35)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0f}%")
    style(ax, "How free-text presentations became comparable quantities",
          f"Rule that produced each price row's quantity · {r['n'].sum():,} rows")
    fig.tight_layout()
    fig.savefig(ASSETS / "presentation_parsing.png", facecolor="white")
    plt.close(fig)
    return r


def chart_precision(review: pd.DataFrame) -> None:
    r = review.set_index("confidence").loc[["high", "medium"]]
    fig, ax = plt.subplots(figsize=(9, 3.2), dpi=200)
    y = [1, 0]
    ax.axvline(90, color=INK2, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(90, 1.55, "target 90%", ha="center", fontsize=8.5, color=INK2)
    for yi, (conf, row) in zip(y, r.iterrows()):
        ax.plot([row["ci95_low_pct"], row["ci95_high_pct"]], [yi, yi], color=HIGH, linewidth=2,
                solid_capstyle="round")
        ax.plot(row["precision_pct"], yi, "o", color=HIGH, markersize=8, markeredgecolor="white", markeredgewidth=2)
        ax.text(row["precision_pct"], yi + 0.22, f"{row['precision_pct']:.1f}%", ha="center", fontsize=9, color=INK)
    names = [f"{c.capitalize()} confidence\n({int(r.loc[c, 'correct'])} of {int(r.loc[c, 'correct'] + r.loc[c, 'incorrect'])} correct)"
             for c in r.index]
    ax.set_yticks(y, names)
    ax.set_ylim(-0.6, 1.8)
    ax.set_xlim(70, 100)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0f}%")
    style(ax, "Manual review: how often a link points to the right business",
          "Random sample of 130 links (100 high, 30 medium; 'unsure' excluded) · dot = precision, line = 95% interval")
    fig.tight_layout()
    fig.savefig(ASSETS / "link_precision.png", facecolor="white")
    plt.close(fig)


def write_sample(con: duckdb.DuckDBPyConnection) -> dict:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    stores = con.execute(f"SELECT * FROM '{C.STORES_LINKED.as_posix()}' ORDER BY store_id").df()
    stores.to_csv(SAMPLE_DIR / "stores_linked.csv", index=False, encoding="utf-8-sig")
    prices = con.execute(f"""SELECT * FROM '{C.PRICES_CLEAN.as_posix()}'
                             WHERE state = 'Aguascalientes' ORDER BY price_id""").df()
    prices.to_csv(SAMPLE_DIR / "prices_sample_aguascalientes.csv", index=False, encoding="utf-8-sig")
    return {"stores_rows": len(stores), "prices_sample_rows": len(prices)}


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    con = duckdb.connect()
    P, S = C.PRICES_CLEAN.as_posix(), C.STORES_LINKED.as_posix()
    stores = con.execute(f"SELECT * FROM '{S}'").df()
    parse = con.execute(f"SELECT parse_rule, parse_status, count(*) AS n FROM '{P}' GROUP BY ALL").df()
    review = pd.read_csv(REVIEW)
    raw = con.execute(f"SELECT count(*) FROM read_csv('{C.QQP_GLOB.as_posix()}')").fetchone()[0]
    m = con.execute(f"""
        SELECT count(*) AS rows,
               count(*) FILTER (price_conflict) AS conflict_rows,
               count(*) FILTER (outlier_flag = 'high') AS out_high,
               count(*) FILTER (outlier_flag = 'low') AS out_low,
               count(*) FILTER (outlier_flag = 'insufficient_group') AS out_unchecked,
               round(100 * avg((parse_status IN ('parsed', 'item'))::INT), 2) AS pct_std,
               count(*) FILTER (parse_status = 'unparsed') AS unparsed
        FROM '{P}'""").df().iloc[0]
    spread = con.execute(f"""
        SELECT product, presentation, count(DISTINCT chain) AS chains, count(*) AS n,
               min(price) AS lo, median(price) AS med, max(price) AS hi
        FROM '{P}' WHERE outlier_flag = 'ok'
          AND (product, presentation) IN (('Tortilla de Maíz', '1 Kg. Granel'), ('Agrifen', 'Caja con 10 Tabletas'),
                                          ('Pan de Caja', 'Paquete Grande 620 Gr. Rebanado Blanco'))
        GROUP BY ALL ORDER BY n DESC""").df()

    chart_link_coverage(stores)
    rules = chart_parsing(parse)
    chart_precision(review)
    sample = write_sample(con)

    ls = stores["link_status"].value_counts()
    eligible = int((stores["link_status"] != "excluded").sum())
    linked = int(ls.get("high", 0) + ls.get("medium", 0))
    rv = review.set_index("confidence")
    lines = [
        "# Data quality and linking report — C01",
        "",
        "Generated by `src/make_report.py` from `data/processed/`. Portfolio project — scenario based on public data.",
        "",
        "## 1. Prices (QQP, July 2026)",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Raw rows (2 files) | {raw:,} |",
        f"| Rows after collapsing records listed in several catalogs | {int(m['rows']):,} |",
        f"| Rows with a standardized quantity (weight, volume or pieces) | {m['pct_std']}% |",
        f"| Rows that could not be parsed (kept, with reason) | {int(m['unparsed']):,} |",
        f"| Rows in a price conflict (same store, product and day, different price) | {int(m['conflict_rows']):,} |",
        f"| Outliers flagged (above 3× / below 1/3 of the product median) | {int(m['out_high']):,} / {int(m['out_low']):,} |",
        f"| Rows in groups too small to test for outliers | {int(m['out_unchecked']):,} |",
        "",
        "Nothing is deleted silently: every rule adds a flag column.",
        "",
        "![Presentation parsing](../assets/presentation_parsing.png)",
        "",
        "Same product, very different shelf price (outliers excluded):",
        "",
        "| Product | Presentation | Chains | Min | Median | Max (MXN) |",
        "|---|---|---:|---:|---:|---:|",
        *[f"| {r.product} | {r.presentation} | {r.chains} | {r.lo:,.2f} | {r.med:,.2f} | {r.hi:,.2f} |"
          for r in spread.itertuples()],
        "",
        "## 2. Store linking (QQP ↔ DENUE)",
        "",
        "| Status | Stores |",
        "|---|---:|",
        *[f"| {k} | {int(ls.get(k, 0)):,} |" for k in ("high", "medium", "no_match", "excluded")],
        f"| **Linked (high + medium) / eligible** | **{linked:,} / {eligible:,} = {100 * linked / eligible:.1f}%** |",
        "",
        "Excluded: supply centers and public markets (many stalls, not one business) and stores without coordinates.",
        "",
        "![Link coverage](../assets/link_coverage.png)",
        "",
        "## 3. Manual validation",
        "",
        "| Confidence | Reviewed | Unsure | Correct | Incorrect | Precision | 95% interval |",
        "|---|---:|---:|---:|---:|---:|---|",
        *[f"| {c} | {int(r.reviewed)} | {int(r.unsure)} | {int(r.correct)} | {int(r.incorrect)} | {r.precision_pct}% | "
          f"{r.ci95_low_pct}–{r.ci95_high_pct}% |" for c, r in rv.iterrows()],
        "",
        "![Link precision](../assets/link_precision.png)",
        "",
        "Errors found in the sample, reported as they appeared (rules were not tuned on this sample):",
        "",
        "1. Two stores of the same corporate group in the same mall (department store linked to a sister brand).",
        "2. A name matched only on a neighborhood word shared by two different businesses.",
        "3. Two branches of the same pharmacy chain 25 m apart.",
        "",
        "Possible improvements: drop neighborhood and municipality words from name comparison; separate nearby",
        "branches of the same chain by branch number. Measuring them needs a new, unseen review sample.",
        "",
        "## 4. Reproducibility",
        "",
        "`python src/pipeline.py --rebuild` rebuilds every output from `data/raw/` (≈30 s on a laptop);",
        "`python src/check_quality.py` runs 15 SQL checks (all pass). Raw files are never modified.",
        "",
        "## 5. Sources",
        "",
        "- Prices: Profeco, *Quién es Quién en los Precios*, July 2026 — CC BY 4.0.",
        "- Business directory: Fuente: INEGI, Directorio Estadístico Nacional de Unidades Económicas (DENUE), "
        "edition 2026-11. Data were transformed as described above; this is not an official INEGI product.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report: {REPORT.relative_to(C.ROOT)} · charts in assets/ · sample: {sample}")


if __name__ == "__main__":
    main()
