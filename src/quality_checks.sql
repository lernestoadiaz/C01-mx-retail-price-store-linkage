-- C01-T12 · Quality checks on the deliverables (spec §7).
-- Each check returns one row: passed (BOOLEAN), detail (VARCHAR).
-- Paths use the placeholders {prices}, {stores} and {qqp_raw}, filled in by src/check_quality.py.

-- name: prices_no_exact_duplicates
WITH d AS (SELECT * EXCLUDE (price_id) FROM '{prices}' GROUP BY ALL HAVING count(*) > 1)
SELECT count(*) = 0 AS passed, count(*) || ' duplicated records (all columns except price_id)' AS detail
FROM d;

-- name: prices_id_unique
SELECT count(*) = count(DISTINCT price_id) AS passed,
       count(*) || ' rows, ' || count(DISTINCT price_id) || ' distinct price_id' AS detail
FROM '{prices}';

-- name: prices_row_count_reconciles_with_raw
SELECT (SELECT count(*) FROM '{prices}')
       = (SELECT count(*) FROM (SELECT * EXCLUDE (catalogo) FROM read_csv('{qqp_raw}') GROUP BY ALL)) AS passed,
       (SELECT count(*) FROM read_csv('{qqp_raw}')) || ' raw rows -> ' || (SELECT count(*) FROM '{prices}')
       || ' after collapsing catalog duplicates' AS detail;

-- name: prices_types
SELECT bool_and(CASE column_name WHEN 'date' THEN column_type = 'DATE'
                                 WHEN 'price' THEN column_type = 'DOUBLE'
                                 WHEN 'unit_price' THEN column_type = 'DOUBLE'
                                 WHEN 'price_conflict' THEN column_type = 'BOOLEAN' END) AS passed,
       string_agg(column_name || ':' || column_type, ', ') AS detail
FROM (DESCRIBE SELECT date, price, unit_price, price_conflict FROM '{prices}');

-- name: prices_positive_or_flagged
SELECT count(*) FILTER (price <= 0 AND outlier_flag = 'ok') = 0 AS passed,
       count(*) FILTER (price <= 0) || ' prices <= 0; '
       || count(*) FILTER (outlier_flag IN ('high', 'low')) || ' outliers flagged' AS detail
FROM '{prices}';

-- name: prices_presentation_standardized_90pct
SELECT avg((parse_status IN ('parsed', 'item'))::INT) >= 0.90 AS passed,
       round(100 * avg((parse_status IN ('parsed', 'item'))::INT), 2) || ' % standardized; '
       || count(*) FILTER (parse_status = 'unparsed') || ' unparsed rows' AS detail
FROM '{prices}';

-- name: prices_unparsed_have_reason
SELECT count(*) FILTER (parse_status = 'unparsed' AND parse_rule IS NULL) = 0 AS passed,
       count(DISTINCT parse_rule) FILTER (parse_status = 'unparsed') || ' reason(s) for unparsed rows' AS detail
FROM '{prices}';

-- name: prices_unit_price_present_when_standardized
SELECT count(*) FILTER (parse_status IN ('parsed', 'item') AND (unit_price IS NULL OR unit_price <= 0)) = 0 AS passed,
       count(*) FILTER (parse_status IN ('parsed', 'item') AND (unit_price IS NULL OR unit_price <= 0))
       || ' standardized rows without a valid unit price' AS detail
FROM '{prices}';

-- name: prices_store_ids_exist
SELECT count(*) = 0 AS passed, count(*) || ' price rows without a store in the master' AS detail
FROM '{prices}' p ANTI JOIN '{stores}' s USING (store_id);

-- name: stores_link_status_valid
SELECT bool_and(link_status IN ('high', 'medium', 'no_match', 'excluded')) AS passed,
       string_agg(DISTINCT link_status, ', ') AS detail
FROM '{stores}';

-- name: stores_excluded_have_reason
SELECT count(*) FILTER (link_status = 'excluded' AND exclusion_reason IS NULL) = 0 AS passed,
       count(*) FILTER (link_status = 'excluded') || ' excluded stores, all with a reason' AS detail
FROM '{stores}';

-- name: stores_linked_have_denue_id
SELECT count(*) FILTER (link_status IN ('high', 'medium') AND denue_id IS NULL) = 0
       AND count(*) FILTER (link_status NOT IN ('high', 'medium') AND denue_id IS NOT NULL) = 0 AS passed,
       count(*) FILTER (link_status IN ('high', 'medium')) || ' linked stores with a DENUE id' AS detail
FROM '{stores}';

-- name: stores_link_rate_75pct
SELECT count(*) FILTER (link_status IN ('high', 'medium')) / count(*) FILTER (link_status <> 'excluded') >= 0.75 AS passed,
       round(100 * count(*) FILTER (link_status IN ('high', 'medium')) / count(*) FILTER (link_status <> 'excluded'), 1)
       || ' % of ' || count(*) FILTER (link_status <> 'excluded') || ' eligible stores' AS detail
FROM '{stores}';

-- name: stores_no_contact_data
SELECT NOT EXISTS (SELECT 1 FROM (DESCRIBE SELECT * FROM '{stores}')
                   WHERE upper(column_name) IN ('TELEFONO', 'CORREOELEC', 'WWW', 'PHONE', 'EMAIL'))
       AND (SELECT count(*) FROM '{stores}'
            WHERE regexp_matches(coalesce(denue_name, '') || ' ' || coalesce(store_name, ''), '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')) = 0
           AS passed,
       'no contact columns or e-mail addresses in the store master' AS detail;

-- name: stores_coordinates_in_mexico
SELECT count(*) FILTER (coord_flag <> 'coord_missing' AND (lat NOT BETWEEN 14 AND 33 OR lon NOT BETWEEN -118 AND -86)) = 0 AS passed,
       count(*) FILTER (coord_flag = 'coord_fixed') || ' fixed, ' || count(*) FILTER (coord_flag = 'coord_missing') || ' missing' AS detail
FROM '{stores}';
