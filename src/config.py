"""Paths and reference tables shared by the C01 pipeline."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
QQP_GLOB = RAW / "2026-07_qqp" / "*.csv"
PROCESSED = ROOT / "data" / "processed"
STAGING = PROCESSED / "_staging"

QQP_STAGING = STAGING / "qqp.parquet"
DENUE_STAGING = STAGING / "denue.parquet"          # built by denue_staging.py
DENUE_CANDIDATES = STAGING / "denue_candidates.parquet"
PRICES_CLEAN = PROCESSED / "prices_clean.parquet"   # deliverable C01-E01
STORES_LINKED = PROCESSED / "stores_linked.parquet" # deliverable C01-E02

# QQP state name -> INEGI state key (CVE_ENT). DENUE uses longer official names for 4 states.
STATE_KEYS = {
    "Aguascalientes": "01", "Baja California": "02", "Baja California Sur": "03", "Campeche": "04",
    "Coahuila": "05", "Colima": "06", "Chiapas": "07", "Chihuahua": "08", "Ciudad de México": "09",
    "Durango": "10", "Guanajuato": "11", "Guerrero": "12", "Hidalgo": "13", "Jalisco": "14",
    "Estado de México": "15", "Michoacán": "16", "Morelos": "17", "Nayarit": "18", "Nuevo León": "19",
    "Oaxaca": "20", "Puebla": "21", "Querétaro": "22", "Quintana Roo": "23", "San Luis Potosí": "24",
    "Sinaloa": "25", "Sonora": "26", "Tabasco": "27", "Tamaulipas": "28", "Tlaxcala": "29",
    "Veracruz": "30", "Yucatán": "31", "Zacatecas": "32",
}

# QQP store type -> compatible SCIAN 2018 activity codes in DENUE (decision D-C01-10)
SCIAN_BY_STORE_TYPE = {
    "Supermercado / Tienda de Autoservicio": ["462111", "462112", "462210", "461110"],
    "Tienda de Conveniencia": ["462112", "461110"],
    "Tienda Departamentales": ["462210", "463211"],
    "Farmacias": ["464111", "464112"],
    "Papelerías": ["465311", "462112"],
    "Tienda de Electrodomésticos": ["466112", "466111", "462210"],
    "Tortillerías": ["311830"],
    "Panaderías": ["311812"],
    "Pescaderías": ["461123"],
    "Zapaterías": ["463310"],
    "Uniformes": ["463211", "315223"],
    "Jugueterías": ["465212"],
}

# Store "chains" that group unrelated small businesses, and store types excluded from linking (D-C01-10)
GENERIC_CHAINS = {"Tortillerias Tradicionales", "Panaderias Tradicionales"}
EXCLUDED_STORE_TYPES = {"Central de Abasto": "supply center (many stalls, not one business)",
                        "Mercados": "public market (many stalls, not one business)"}

# How some chains name their units in DENUE (D-C01-11). Matched as whole words in NOM_ESTAB.
CHAIN_ALIASES = {
    "Wal-mart": ["SUPERCENTER", "WALMART", "WAL MART"],
    "Wal-mart Express": ["SUPERAMA", "WALMART EXPRESS"],
    "Bodega Aurrera": ["BODEGA AURRERA", "BODEGA"],
    "Bodega Aurrera Express": ["BODEGA AURRERA EXPRESS", "BODEGA EXPRESS", "MI BODEGA"],
    "La Comer": ["COMER", "LACOMER"],
    "Hipermercado Soriana": ["SORIANA"],
    "Mega Soriana": ["SORIANA"],
    "Sanborn S Hnos.": ["SANBORNS"],
    "Sears Roebuck de Mexico": ["SEARS"],
    "H.e.b.": ["HEB"],
    "Superissste": ["SUPERISSSTE", "ISSSTE"],
}

# Price rules (D-C01-08)
OUTLIER_LOW, OUTLIER_HIGH, OUTLIER_MIN_GROUP = 1 / 3, 3.0, 5

# Linking rules (D-C01-10)
MAX_DISTANCE_M = 300
HIGH = {"name": 85, "distance_m": 150, "margin": 5}
MEDIUM = {"name": 70, "distance_m": 300}
WEIGHTS = {"name": 0.50, "address": 0.25, "distance": 0.25}

EXCEL_MAX_ROWS = 1_048_575  # 1,048,576 rows per sheet minus the header
