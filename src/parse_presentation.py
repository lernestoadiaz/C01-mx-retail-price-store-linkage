"""Parse QQP's free-text `presentacion` into a standardized quantity.

Returns the total quantity in a base unit so prices can be compared per unit:
  - mass   -> grams (g)
  - volume -> millilitres (ml)
  - count  -> pieces (pza): tablets, capsules, sheets, rolls, sachets...

Medicine strengths (e.g. "de 500 Mg.") are doses, not quantities, and are
ignored when a count is present. Multipacks ("con 6 Botellas de 355 Ml.")
are multiplied out (6 x 355 ml = 2,130 ml).

Draft for stage E2 (C01-T06): rules are tuned on July 2026 values.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata

MASS = {"g": 1, "gr": 1, "grs": 1, "gramo": 1, "gramos": 1, "kg": 1000, "kgs": 1000, "kilo": 1000, "kilos": 1000}
VOLUME = {"ml": 1, "mililitros": 1, "l": 1000, "lt": 1000, "lts": 1000, "litro": 1000, "litros": 1000}
COUNT_WORDS = (
    "pieza piezas pza pzas tableta tabletas capsula capsulas comprimido comprimidos gragea grageas "
    "sobre sobres ampolleta ampolletas ovulo ovulos jeringa jeringas hoja hojas rollo rollos pliego pliegos "
    "toalla toallas panal panales parche parches supositorio supositorios perla perlas tubo tubos "
    "frasco frascos bolsa bolsas lata latas botella botellas caja cajas paquete paquetes vaso vasos "
    "ceras crayones colores lapices plumas marcadores barras huevos unidades toallitas dosis piezass"
).split()
COUNT = set(COUNT_WORDS)
# containers: when followed by "de <qty><mass/volume>" they mean "N containers of X each"
CONTAINERS = {"botella", "botellas", "lata", "latas", "frasco", "frascos", "bolsa", "bolsas", "caja", "cajas",
              "sobre", "sobres", "paquete", "paquetes", "vaso", "vasos", "tubo", "tubos", "barras", "rollos"}
DOSE_UNITS = {"mg", "mcg", "ui", "g/ml", "mg/ml"}
NUM = r"(\d+(?:[.,]\d+)?)"
TOKEN = re.compile(NUM + r"\s*([a-z]+)\.?")
MULTIPACK = re.compile(r"(?:con|c/)\s*(\d+)\s+([a-z]+)\s+(?:de|con)\s+" + NUM + r"\s*([a-z]+)")
COUNT_PREFIX = re.compile(r"(?:^|\b)(?:con|c/)\s*(\d+)\b\s*([a-z]+)?")
ITEM_ONLY = re.compile(r"^(pieza|pza|manojo|pliego|bolsa)\b(?!.*\d)|^(pieza|pza)\b|^caja$")
PER_KG = re.compile(r"contenido variable\. kg\b")
ELECTRONICS = re.compile(r"\b(plgs|laptop|memoria (interna|ram))\b")
PACKS_EACH = re.compile(r"^(\d+)\s+(?:cajas|paquetes|frascos)\b.*\bc/u\b")
APPAREL = re.compile(r"\btalla\b")


@dataclass
class Parsed:
    quantity: float | None
    unit: str | None          # "g", "ml", "pza"
    status: str               # "parsed" | "item" | "unparsed"
    rule: str                 # which rule produced the result, or why it failed


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text.lower()).strip()


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def _measure(value: float, unit: str) -> tuple[float, str] | None:
    if unit in MASS:
        return value * MASS[unit], "g"
    if unit in VOLUME:
        return value * VOLUME[unit], "ml"
    return None


def parse(presentacion: str, catalogo: str | None = None) -> Parsed:
    t = normalize(presentacion)
    t = re.sub(r"\b(una|un)\s+(?=[a-z])", "1 ", t)   # "con una ampolleta" -> "con 1 ampolleta"
    cat = normalize(catalogo or "")          # may hold several catalogs: "basicos | medicamentos"
    is_medicine = "medicamentos" in cat

    # 1. Multipack: "con 6 botellas de 355 ml" / "2 cajas con 30 tabletas"
    m = MULTIPACK.search(t)
    if m:
        n, word, value, unit = int(m.group(1)), m.group(2), _num(m.group(3)), m.group(4)
        lead = re.match(r"^(\d+)\s+(?:cajas|paquetes|frascos)\s+con", t)   # "2 cajas con 30 tabletas"
        factor = int(lead.group(1)) if lead else 1
        meas = _measure(value, unit)
        if meas and not is_medicine and word in CONTAINERS | {"botellas", "latas"}:
            return Parsed(factor * n * meas[0], meas[1], "parsed", "multipack")
        if word in COUNT:
            return Parsed(float(factor * n), "pza", "parsed", "count_with_dose" if unit in DOSE_UNITS else "count")

    # 2. Leading or "con N <count word>": medicines and counted goods
    lead = re.match(r"^(\d+)\s+(?:cajas|paquetes|frascos)\s+con\s+(\d+)\s+([a-z]+)", t)
    if lead and lead.group(3) in COUNT:
        return Parsed(float(int(lead.group(1)) * int(lead.group(2))), "pza", "parsed", "count")
    if PER_KG.search(t):
        return Parsed(1000.0, "g", "parsed", "per_kg")
    m = COUNT_PREFIX.search(t)
    if m and (m.group(2) is None or m.group(2) in COUNT or _measure(1, m.group(2)) is None):
        # "c/18 blanco" (eggs), "con 80 toallitas": a count; a unit word right after means a measure
        if m.group(2) not in DOSE_UNITS:
            each = PACKS_EACH.match(t)
            factor = int(each.group(1)) if each else 1
            return Parsed(float(factor * int(m.group(1))), "pza", "parsed", "count")

    # 3. First mass/volume/count token
    for value, unit in TOKEN.findall(t):
        meas = _measure(_num(value), unit)
        if meas:
            return Parsed(meas[0], meas[1], "parsed", "measure")
        if unit in COUNT:
            return Parsed(_num(value), "pza", "parsed", "count")

    # 4. Sold by the item with no number ("Pieza", "Manojo")
    if ITEM_ONLY.match(t):
        return Parsed(1.0, "pza", "parsed", "single_item")

    # 5. Apparel (school uniforms) is priced per garment
    if APPAREL.search(t):
        return Parsed(1.0, "pza", "item", "apparel")

    # 6. Durable goods: model descriptions, one item per price
    if "electrodomesticos" in cat or "tenis" in cat or ELECTRONICS.search(t):
        return Parsed(1.0, "pza", "item", "durable_good")
    return Parsed(None, None, "unparsed", "no_quantity_found")
