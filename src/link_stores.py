"""C01-T10 · Store master and QQP <-> DENUE linking -> stores_linked.parquet.

Design D-C01-10:
1. Supply centers and public markets are excluded (many stalls, not one business).
2. Candidates: DENUE units within 300 m whose activity code fits the store type.
3. Score = 50 % name + 25 % address + 25 % distance. Generic words (TORTILLERIA,
   FARMACIA...) and generic chain names are removed before comparing names;
   a chain counts as a name match only when it (or a known alias, D-C01-11)
   appears in DENUE's NOM_ESTAB.
4. Confidence: high (name >= 85, <= 150 m, margin >= 5 over the 2nd candidate),
   medium (name >= 70, <= 300 m), otherwise no_match.
"""
from __future__ import annotations

import re
import unicodedata

import duckdb
import pandas as pd
from rapidfuzz import fuzz

import config as C

GENERIC_WORDS = re.compile(
    r"\b(TORTILLERIAS?|PANADERIAS?|PANIFICADORA|FARMACIAS?|ZAPATERIAS?|PAPELERIAS?|PESCADERIAS?|UNIFORMES|"
    r"MINI ?SUPER|ABARROTES|SUCURSAL|SUC|TIENDAS?|Y|SA|DE|CV|S|A|RL|SAPI|DEL|LA|EL|LOS|LAS|MEXICO)\b"
)


def norm(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", text)).strip()


def core(text: str | None) -> str:
    """Distinctive part of a business name (generic words removed)."""
    return re.sub(r"\s+", " ", GENERIC_WORDS.sub(" ", norm(text))).strip()


def build_store_master(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    stores = con.execute(f"""
        SELECT store_id,
               any_value(cadena_comercial) AS chain, any_value(giro) AS store_type,
               any_value(nombre_comercial) AS store_name, any_value(direccion) AS address,
               any_value(estado) AS state, any_value(municipio) AS municipality,
               any_value(latitud) AS lat_raw, any_value(longitud) AS lon,
               count(*) AS price_rows
        FROM '{C.QQP_STAGING.as_posix()}'
        GROUP BY store_id
        ORDER BY store_id
    """).df()
    stores["state_key"] = stores["state"].map(C.STATE_KEYS)
    stores["coord_flag"] = "ok"
    stores.loc[stores["lat_raw"].isna() | stores["lon"].isna(), "coord_flag"] = "coord_missing"
    neg = stores["lat_raw"] < 0
    stores.loc[neg, "coord_flag"] = "coord_fixed"           # sign error inside Mexico (D-C01-08)
    stores["lat"] = stores["lat_raw"].abs()
    cols = ["store_id", "chain", "store_type", "store_name", "address", "state", "state_key", "municipality",
            "lat", "lon", "coord_flag", "price_rows"]
    return stores[cols]


def candidates(con: duckdb.DuckDBPyConnection, stores: pd.DataFrame) -> pd.DataFrame:
    mapping = pd.DataFrame([(t, c) for t, codes in C.SCIAN_BY_STORE_TYPE.items() for c in codes],
                           columns=["store_type", "scian"])
    con.register("stores", stores[stores["coord_flag"] != "coord_missing"])
    con.register("mapping", mapping)
    deg_lat = C.MAX_DISTANCE_M / 111_000            # bounding box before the exact distance
    return con.execute(f"""
        WITH pairs AS (
            SELECT s.store_id, d.*,
                   2 * 6371000 * asin(sqrt(
                       pow(sin(radians(d.lat - s.lat) / 2), 2) +
                       cos(radians(s.lat)) * cos(radians(d.lat)) * pow(sin(radians(d.lon - s.lon) / 2), 2)
                   )) AS distance_m
            FROM stores s
            JOIN mapping m ON m.store_type = s.store_type
            JOIN '{C.DENUE_CANDIDATES.as_posix()}' d
              ON d.CODIGO_ACT = m.scian
             AND d.lat BETWEEN s.lat - {deg_lat} AND s.lat + {deg_lat}
             AND d.lon BETWEEN s.lon - {deg_lat} / cos(radians(s.lat)) AND s.lon + {deg_lat} / cos(radians(s.lat))
        )
        SELECT * FROM pairs WHERE distance_m <= {C.MAX_DISTANCE_M}
    """).df()


def score(cand: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    s = stores.set_index("store_id")
    chain = cand["store_id"].map(s["chain"])
    generic = chain.isin(C.GENERIC_CHAINS)
    q_core = cand["store_id"].map(s["store_name"]).map(core)
    d_core = (cand["NOM_ESTAB"].fillna("") + " " + cand["RAZ_SOCIAL"].fillna("")).map(core)
    d_brand = cand["NOM_ESTAB"].map(core)
    chain_core = chain.map(core)

    # QQP names often end in "Sucursal <branch>": compare the full name and the part before "Sucursal"
    q_short = cand["store_id"].map(s["store_name"]).map(lambda x: core(re.split(r"(?i)\bsucursal\b", str(x))[0]))
    name = [max(fuzz.token_set_ratio(a, d) if a and d else 0.0, fuzz.token_set_ratio(b, d) if b and d else 0.0)
            for a, b, d in zip(q_core, q_short, d_core)]
    aliases = chain.map(lambda c: [norm(a) for a in C.CHAIN_ALIASES.get(c, [])])
    chain_hit = [
        (not g) and ((bool(c) and fuzz.partial_ratio(c, b) >= 90)
                     or any(re.search(rf"\b{re.escape(a)}\b", n) for a in al))
        for g, c, b, al, n in zip(generic, chain_core, d_brand, aliases, cand["NOM_ESTAB"].map(norm))
    ]
    cand["name_score"] = [100.0 if hit else n for hit, n in zip(chain_hit, name)]
    cand["chain_hit"] = chain_hit
    q_addr = cand["store_id"].map(s["address"]).map(norm)
    d_addr = (cand["NOM_VIAL"].fillna("") + " " + cand["NUMERO_EXT"].fillna("")).map(norm)
    cand["address_score"] = [fuzz.token_set_ratio(a, b) for a, b in zip(q_addr, d_addr)]
    cand["distance_score"] = 100 * (1 - cand["distance_m"].clip(upper=C.MAX_DISTANCE_M) / C.MAX_DISTANCE_M)
    w = C.WEIGHTS
    cand["score"] = (w["name"] * cand["name_score"] + w["address"] * cand["address_score"]
                     + w["distance"] * cand["distance_score"])
    return cand


def pick(cand: pd.DataFrame) -> pd.DataFrame:
    cand = cand.sort_values(["store_id", "score"], ascending=[True, False])
    cand["rank"] = cand.groupby("store_id").cumcount()
    best = cand[cand["rank"] == 0].set_index("store_id")
    second = cand[cand["rank"] == 1].set_index("store_id")["score"]
    best["margin"] = best["score"] - second.reindex(best.index).fillna(0)
    best["candidates"] = cand.groupby("store_id").size()
    high = (best["name_score"] >= C.HIGH["name"]) & (best["distance_m"] <= C.HIGH["distance_m"]) \
        & (best["margin"] >= C.HIGH["margin"])
    medium = (best["name_score"] >= C.MEDIUM["name"]) & (best["distance_m"] <= C.MEDIUM["distance_m"])
    best["link_status"] = "no_match"
    best.loc[medium, "link_status"] = "medium"
    best.loc[high, "link_status"] = "high"
    return best


def build(con: duckdb.DuckDBPyConnection) -> dict:
    stores = build_store_master(con)
    stores["exclusion_reason"] = stores["store_type"].map(C.EXCLUDED_STORE_TYPES)
    stores.loc[stores["coord_flag"].eq("coord_missing") & stores["exclusion_reason"].isna(),
               "exclusion_reason"] = "no coordinates"
    eligible = stores[stores["exclusion_reason"].isna()]

    best = pick(score(candidates(con, eligible), eligible))
    keep = {"denue_id": "denue_id", "NOM_ESTAB": "denue_name", "CODIGO_ACT": "scian_code",
            "NOMBRE_ACT": "scian_activity", "PER_OCU": "staff_range", "CVE_ENT": "denue_state_key",
            "distance_m": "distance_m", "name_score": "name_score", "address_score": "address_score",
            "score": "score", "margin": "margin", "candidates": "candidates", "link_status": "link_status"}
    out = stores.merge(best[list(keep)].rename(columns=keep), left_on="store_id", right_index=True, how="left")
    out.loc[out["exclusion_reason"].notna(), "link_status"] = "excluded"
    out["link_status"] = out["link_status"].fillna("no_match")
    out["candidates"] = out["candidates"].fillna(0).astype(int)
    unlinked = ~out["link_status"].isin(["high", "medium"])
    out.loc[unlinked, [c for c in keep.values() if c not in ("link_status", "candidates")]] = None
    out = out.round({"distance_m": 1, "name_score": 1, "address_score": 1, "score": 1, "margin": 1})
    out.to_parquet(C.STORES_LINKED, index=False)

    counts = out["link_status"].value_counts().to_dict()
    n_elig = len(eligible)
    return {"stores": len(out), "eligible": n_elig, **counts,
            "pct_high_or_medium": round(100 * (counts.get("high", 0) + counts.get("medium", 0)) / n_elig, 1)}


if __name__ == "__main__":
    print(build(duckdb.connect()))
