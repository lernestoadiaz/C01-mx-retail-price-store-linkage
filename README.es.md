# Precios al menudeo en México × directorio oficial de negocios: limpieza y vinculación de tiendas

[English](README.md) · **Español**

> 1.4 millones de registros de precios desordenados convertidos en una tabla limpia y comparable por unidad, con 81 % de las tiendas vinculadas al directorio oficial de negocios de México — 99 % de los vínculos de confianza alta verificados como correctos en una revisión manual.

![Porcentaje de tiendas vinculadas al directorio oficial de negocios](assets/link_coverage.png)

*Proyecto de portafolio — escenario basado en datos públicos.*

## El problema
Un equipo de precios de una cadena minorista monitorea a la competencia con *Quién es Quién en los Precios* (QQP) de Profeco: unas 1,900 tiendas y 1.4 millones de precios al mes. Tal como llegan, los datos no se pueden comparar: las presentaciones están en texto libre ("Canasta con 6 Botellas de 355 Ml."), hay registros repetidos entre catálogos y nada indica el tamaño de cada tienda ni a qué se dedica realmente. El equipo necesita una tabla de precios limpia con precio por kg, litro o pieza, y cada tienda vinculada al directorio de negocios del INEGI (DENUE) para conocer su actividad y tamaño, con un nivel de confianza por vínculo y un proceso que pueda repetir cada mes.

## El resultado
- **1,410,532 filas originales → 1,390,200 registros limpios**: 20,332 duplicados agrupados y nada borrado en silencio; los conflictos y los valores atípicos se marcan, no se eliminan.
- **99.97 % de las filas con cantidad estandarizada** (g, ml o piezas) y precio unitario; solo 409 filas no se pudieron interpretar, cada una con su motivo.
- **1,383 de 1,705 tiendas elegibles (81.1 %) vinculadas a DENUE**; una revisión manual de 130 vínculos al azar encontró **99.0 % de precisión en confianza alta** (intervalo al 95 %: 94.5–99.8 %).
- Entregables: `prices_clean.parquet`, `stores_linked.parquet`, exportación a CSV/Excel bajo demanda, un [reporte de calidad](reports/quality_report.md) (en inglés) y 15 verificaciones de calidad en SQL.

## Hallazgos clave
1. **Mismo producto, precios muy distintos.** Una caja de 10 tabletas de Agrifen costó entre 19.90 y 68.00 MXN en 61 cadenas, y un kilo de tortilla de maíz entre 11 y 35 MXN; la comparación solo es posible después de estandarizar cantidades.
2. **Las fuentes no coincidían en formas que rompen una unión ingenua.** DENUE mezcla dos codificaciones de texto (35 líneas); cuatro estados se llaman distinto en cada fuente; una tienda tenía el signo de la latitud invertido; 45 % de las tiendas de QQP están bajo etiquetas genéricas como "Tortillerías Tradicionales".
3. **La vinculación funciona mejor con cadenas que con negocios independientes.** Tiendas de conveniencia y departamentales llegaron a 92 %, tiendas de uniformes a 65 %: los negocios independientes cambian de nombre y dirección con más frecuencia.

---

## Datos
| | Precios | Directorio de negocios |
|---|---|---|
| Fuente | [Profeco — *Quién es Quién en los Precios* 2026](https://www.datos.gob.mx/dataset/programa_quien_es_quien_precios_2026) (datos.gob.mx) | [INEGI — *Directorio Estadístico Nacional de Unidades Económicas* (DENUE)](https://inegi.org.mx/app/descarga/) |
| Licencia | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es) | Términos de libre uso del INEGI: *Fuente: INEGI, DENUE* |
| Edición / descarga | Julio 2026, descargado el 2026-12-01 | Edición 2026-11 (diccionario de datos del 2026-11-25), descargado el 2026-12-03 |
| Tamaño | 1,410,532 filas · 445 MB · 2 CSV | 3,226,286 filas · 1.8 GB · 5 CSV (manufactura 31–33 y comercio al por menor 46) |

Los archivos originales superan el límite de GitHub, por eso no están en el repositorio. Descárgalos de las fuentes anteriores en `data/raw/2026-07_qqp/` y `data/raw/2026-11_denue/`. En `data/sample/` hay una muestra lista para usar (maestro completo de tiendas y todos los precios de un estado); los resultados completos están en el Release de GitHub.

DENUE se transformó para este proyecto (reparación de codificación, filtrado, vinculación); no es un producto oficial del INEGI. Teléfonos, correos y sitios web se descartan en el primer paso y no llegan a ninguna salida.

## Proceso
1. **Diagnóstico** — perfilado de ambas fuentes con SQL ([QQP](notebooks/01_profile_qqp.ipynb), [DENUE](notebooks/02_profile_denue.ipynb)): duplicados, precios en conflicto, atípicos, 3,163 presentaciones en texto libre, codificación mezclada, nombres de estado distintos.
2. **Diseño** — reglas de limpieza que marcan en lugar de borrar; un intérprete de presentaciones (paquetes multiplicados, dosis de medicamentos ignoradas, bienes duraderos por pieza); vinculación por distancia (≤ 300 m), actividad compatible, nombre y dirección, con niveles de confianza alta / media.
3. **Construcción** — un solo comando ejecuta todo: DuckDB para la carga y las uniones sobre millones de filas, pandas y RapidFuzz para normalizar texto y comparar nombres, salidas en Parquet y exportación a CSV/Excel que respeta el límite de filas de Excel.
4. **Validación** — 15 verificaciones en SQL, todas aprobadas; revisión manual a ciegas de 130 vínculos; reconstrucción desde cero en un entorno nuevo con resultados idénticos. Los tres vínculos incorrectos encontrados están documentados en el reporte, no se "ajustaron" para ocultarlos.

## Herramientas
Python · DuckDB (SQL) · pandas · RapidFuzz · PyArrow (Parquet) · openpyxl · matplotlib · Jupyter

## Estructura del proyecto
```
data/
  raw/         datos originales (nunca se modifican; no están en el repo)
  processed/   datos de salida (Parquet; staging en processed/_staging)
  sample/      maestro de tiendas + precios de un estado, en CSV
notebooks/     perfilado de cada fuente
src/           pipeline, verificaciones de calidad, exportación, reporte
reports/       reporte de calidad y resultados de la revisión manual
assets/        gráficas
```

## Cómo ejecutar
```bash
git clone https://github.com/lernestoadiaz/C01-mx-retail-price-store-linkage.git
cd C01-mx-retail-price-store-linkage
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python src/check_env.py              # revisa Python, paquetes y archivos originales
python src/pipeline.py --rebuild     # data/raw -> data/processed (~30 s)
python src/check_quality.py          # 15 verificaciones en SQL
python src/export.py stores --format xlsx
python src/export.py prices --format csv --state "Jalisco"
python src/make_report.py            # reporte, gráficas y muestra
```
Salidas: `data/processed/prices_clean.parquet`, `data/processed/stores_linked.parquet` y `data/processed/exports/`. Requiere Python 3.12 o superior.

## Licencia
Código: [MIT](LICENSE). Datos: ver las licencias de cada fuente en [Datos](#datos); los datos derivados conservan esos términos.

## Sobre mí
Luis Acosta — Data & BI Analyst.
