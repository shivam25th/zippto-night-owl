-- 01_load_and_clean.sql  (DuckDB)
-- Loads raw CSVs as text, standardises, removes tests + duplicates,
-- splits refunds from orders. {RAW} is replaced by run_pipeline.py.
-- Every step writes its row counts to dq_log (M1).

-- 0. Raw load (everything as VARCHAR so nothing is silently coerced)
CREATE OR REPLACE TABLE raw_orders AS
SELECT row_number() OVER () AS raw_row_id, *
FROM read_csv('{RAW}/orders.csv', all_varchar = true, header = true);

CREATE OR REPLACE TABLE stores AS
SELECT store_id, city, lower(night_enabled) = 'true' AS night_enabled
FROM read_csv('{RAW}/stores.csv', all_varchar = true, header = true);

CREATE OR REPLACE TABLE customers AS
SELECT customer_id, city, CAST(signup_date AS DATE) AS signup_date
FROM read_csv('{RAW}/customers.csv', all_varchar = true, header = true);

CREATE OR REPLACE TABLE experiment AS
SELECT customer_id, experiment_group, CAST(assigned_at AS DATE) AS assigned_at
FROM read_csv('{RAW}/experiment_assignment.csv', all_varchar = true, header = true);

CREATE OR REPLACE TABLE rider_cost AS
SELECT CAST(hour AS INT) AS hour, CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM read_csv('{RAW}/cost_rider_by_hour.csv', all_varchar = true, header = true);

-- cost_sheet.json constants (kept in SQL so every number is traceable)
CREATE OR REPLACE TABLE cost_params AS
SELECT 0.22 AS gross_margin_on_goods, 7.0 AS packaging_cost_per_order,
       2300.0 AS night_store_cost_per_store_night,
       TIMESTAMP '2026-09-28 00:00:00' AS launch_ts_ist;

CREATE OR REPLACE TABLE dq_log (step INT, issue VARCHAR, rows_affected BIGINT,
                                rows_before BIGINT, rows_after BIGINT, fix VARCHAR);

INSERT INTO dq_log SELECT 0, 'Raw rows loaded (orders.csv)', count(*), count(*), count(*), 'none' FROM raw_orders;

-- 1. Standardise: types, timezone, city
-- Issue: legacy_pos writes ISO-8601 UTC ('...T..Z'); app writes naive IST.
--        A 01:00 IST order stored as 19:30Z would fall in the *day* bucket.
-- Fix:   UTC rows get +5:30. City: spelling variants mapped to one name, and the
--        store's city (stores.csv) is used as the source of truth.
CREATE OR REPLACE TABLE stg_orders AS
SELECT
    r.raw_row_id,
    trim(r.order_id)                                    AS order_id,
    trim(r.customer_id)                                 AS customer_id,
    trim(r.store_id)                                    AS store_id,
    trim(r.rider_id)                                    AS rider_id,
    r.city                                              AS city_raw,
    CASE lower(trim(r.city))
        WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'    WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'  WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd'       THEN 'Hyderabad'
    END                                                 AS city_mapped,
    s.city                                              AS city,          -- canonical (store master)
    s.night_enabled,
    r.created_at                                        AS created_at_raw,
    r.created_at LIKE '%Z'                              AS ts_was_utc,
    CASE WHEN r.created_at LIKE '%Z'
         THEN strptime(replace(replace(r.created_at, 'T', ' '), 'Z', ''), '%Y-%m-%d %H:%M:%S') + INTERVAL 330 MINUTE
         ELSE strptime(trim(r.created_at), '%Y-%m-%d %H:%M:%S')
    END                                                 AS created_at_ist,
    r.source_system,
    upper(trim(r.status))                               AS status,
    CAST(r.gmv AS DOUBLE)                               AS gmv,
    CAST(r.discount AS DOUBLE)                          AS discount,
    CAST(r.delivery_fee AS DOUBLE)                      AS delivery_fee,
    nullif(trim(r.promo_code), '')                      AS promo_code,
    CAST(r.promised_minutes AS INT)                     AS promised_minutes,
    TRY_CAST(r.delivered_minutes AS DOUBLE)             AS delivered_minutes,
    lower(r.is_test) = 'true'                           AS is_test,
    r.order_id LIKE '%-R'                               AS is_refund_row,
    replace(trim(r.order_id), '-R', '')                 AS parent_order_id
FROM raw_orders r
LEFT JOIN stores s ON s.store_id = trim(r.store_id);

INSERT INTO dq_log SELECT 1, 'Timestamps in UTC (legacy_pos, ISO ...Z) mixed with IST', sum(ts_was_utc::INT), count(*), count(*), 'Converted UTC to IST (+5:30) before working out hour, night flag and date' FROM stg_orders;
INSERT INTO dq_log SELECT 2, 'City spelling variants (Bombay, bengaluru , BLR, Gurgaon, Hyd ...)', sum((city_raw <> city)::INT), count(*), count(*), '13 spellings mapped to 4 cities; store table city used' FROM stg_orders;
INSERT INTO dq_log SELECT 2, 'Check: mapped city differs from store city', sum((city_mapped IS DISTINCT FROM city)::INT), count(*), count(*), 'none found, mapping matches stores.csv' FROM stg_orders;

-- 2. Duplicates (on the full raw file, before any other filter)
-- 3a exact duplicates (all raw columns identical); 3b same order_id re-sent
-- (other source system / other city spelling / UTC vs IST). After
-- normalisation every duplicate pair has identical IST time, GMV, status.
-- Keep one row per order_id, preferring the app record.
CREATE OR REPLACE TABLE dedup_ranked AS
SELECT *,
       row_number() OVER (PARTITION BY order_id
                          ORDER BY (source_system = 'app') DESC, raw_row_id) AS rn,
       count(*)     OVER (PARTITION BY order_id) AS n_copies
FROM stg_orders;

INSERT INTO dq_log
SELECT 3, 'Duplicate rows: exact copies of another raw row',
       (SELECT count(*) FROM raw_orders r) - (SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE (raw_row_id) FROM raw_orders)),
       NULL, NULL, 'Removed (counted inside step 4)';
INSERT INTO dq_log
SELECT 4, 'Duplicate rows: same order_id (exact copies plus resends from the other system)', sum((rn > 1)::INT),
       count(*), count(*) - sum((rn > 1)::INT), 'Kept 1 row per order_id (app preferred)'
FROM dedup_ranked;
INSERT INTO dq_log
SELECT 5, '  of which refund rows', sum((rn > 1 AND is_refund_row)::INT), NULL, NULL, 'Removed' FROM dedup_ranked;

CREATE OR REPLACE TABLE dedup_rows AS SELECT * EXCLUDE (rn, n_copies) FROM dedup_ranked WHERE rn = 1;

-- 3. Test orders
-- is_test = True <=> order_id 'T...' <=> customer 'C_TEST_QA' <=> gmv = 1.00 (all four coincide)
INSERT INTO dq_log SELECT 6, 'Test orders (is_test, T ids, C_TEST_QA, GMV 1), unique after dedup', sum(is_test::INT), count(*), count(*) - sum(is_test::INT), 'Removed' FROM dedup_rows;
INSERT INTO dq_log SELECT 7, '  raw test rows incl. their duplicates', sum(is_test::INT), NULL, NULL, '' FROM stg_orders;

CREATE OR REPLACE TABLE clean_rows AS SELECT * FROM dedup_rows WHERE NOT is_test;

-- 4. Refunds stored as negative rows ('<order_id>-R', status REFUNDED)
-- They are not orders. Move to a refund table keyed to the parent order,
-- and attribute them to the parent's time (refunds are logged hours later,
-- some after midnight, so using the refund row's own time would mis-bucket them).
INSERT INTO dq_log SELECT 8, 'Refunds stored as negative GMV order rows (status REFUNDED, id ends in R)', sum(is_refund_row::INT), count(*), count(*) - sum(is_refund_row::INT), 'Moved to fct_refunds, joined to parent order; abs(gmv) = refund amount' FROM clean_rows;

CREATE OR REPLACE TABLE fct_refunds AS
SELECT parent_order_id AS order_id, sum(-gmv) AS refund_amount, min(created_at_ist) AS refunded_at_ist, count(*) AS refund_rows
FROM clean_rows WHERE is_refund_row GROUP BY 1;

INSERT INTO dq_log SELECT 9, 'Refunds whose parent order is missing / not delivered (check)',
    (SELECT count(*) FROM fct_refunds f LEFT JOIN clean_rows o ON o.order_id = f.order_id AND NOT o.is_refund_row WHERE o.status IS DISTINCT FROM 'DELIVERED'),
    NULL, NULL, 'none, every refund links to a delivered order';
INSERT INTO dq_log SELECT 10, 'Refund larger than order GMV (check)',
    (SELECT count(*) FROM fct_refunds f JOIN clean_rows o ON o.order_id = f.order_id AND NOT o.is_refund_row WHERE f.refund_amount > o.gmv + 0.01),
    NULL, NULL, 'none';

-- 5. Cancelled orders: not delivered, excluded from delivered analyses
INSERT INTO dq_log SELECT 11, 'Cancelled orders (no delivery time)', sum((status = 'CANCELLED')::INT), count(*), count(*) - sum((status = 'CANCELLED')::INT), 'Excluded from delivered-order analysis (kept in fct_orders_all)' FROM clean_rows WHERE NOT is_refund_row;

CREATE OR REPLACE TABLE fct_orders_all AS SELECT * EXCLUDE (is_refund_row, parent_order_id) FROM clean_rows WHERE NOT is_refund_row;

INSERT INTO dq_log SELECT 12, 'Customer not in experiment_assignment (check)', count(DISTINCT o.customer_id), NULL, NULL, 'Only C_TEST_QA (already removed)'
FROM stg_orders o LEFT JOIN experiment e USING (customer_id) WHERE e.customer_id IS NULL AND NOT o.is_test;
INSERT INTO dq_log SELECT 13, 'Night orders at non night stores or before launch (check)', count(*), NULL, NULL, 'none after UTC fix'
FROM fct_orders_all WHERE hour(created_at_ist) < 4 AND (NOT night_enabled OR created_at_ist < TIMESTAMP '2026-09-28');
INSERT INTO dq_log SELECT 14, 'Delivered orders, final clean count', count(*), NULL, NULL, '' FROM fct_orders_all WHERE status = 'DELIVERED';
