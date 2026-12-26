-- 02_marts.sql (DuckDB): analysis tables and the margin build up.
--
-- Margin per delivered order, from cost_sheet.json:
--   net revenue = 22% of (GMV less discount) plus delivery fee
--   contribution margin = net revenue less rider cost (by IST hour),
--                         less Rs 7 packaging,
--                         less night store cost (Rs 2,300 per night store per night,
--                         spread over that store's orders that night)
-- Refunds are kept out of CM, as the brief defines it. cm_after_refund is a
-- sensitivity check that treats the refund as lost cash.

CREATE OR REPLACE TABLE fct_delivered AS
WITH base AS (
    SELECT o.*,
           CAST(o.created_at_ist AS DATE)                         AS order_date,
           hour(o.created_at_ist)                                 AS order_hour,
           hour(o.created_at_ist) < 4                             AS is_night,
           o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'    AS is_post_launch,
           CAST(date_trunc('week', o.created_at_ist) AS DATE)     AS week_start,
           CAST(date_diff('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) // 7 AS INT) + 1 AS week_num,
           coalesce(f.refund_amount, 0)                           AS refund_amount,
           f.order_id IS NOT NULL                                 AS is_refunded,
           e.experiment_group
    FROM fct_orders_all o
    LEFT JOIN fct_refunds f USING (order_id)
    LEFT JOIN experiment e USING (customer_id)
    WHERE o.status = 'DELIVERED'
),
store_night_orders AS (   -- orders per store-night (for cost allocation)
    SELECT store_id, order_date, count(*) AS n FROM base WHERE is_night AND is_post_launch GROUP BY ALL
)
SELECT b.*,
       CASE WHEN b.order_hour < 4  THEN '1 Night 00-04'
            WHEN b.order_hour < 6  THEN '2 Early 04-06'
            WHEN b.order_hour < 12 THEN '3 Morning 06-12'
            WHEN b.order_hour < 17 THEN '4 Afternoon 12-17'
            WHEN b.order_hour < 22 THEN '5 Evening 17-22'
            ELSE                        '6 Late 22-24' END            AS hour_band,
       CASE WHEN b.is_night THEN 'Night' ELSE 'Day' END               AS day_night,
       b.delivered_minutes <= b.promised_minutes                      AS on_time,
       b.gmv - b.refund_amount                                        AS net_gmv,
       b.gmv - b.discount                                             AS gmv_after_discount,
       0.22 * (b.gmv - b.discount)                                    AS goods_margin,
       0.22 * (b.gmv - b.discount) + b.delivery_fee                   AS net_revenue,
       rc.rider_cost_per_order                                        AS rider_cost,
       7.0                                                            AS packaging_cost,
       CASE WHEN b.is_night AND b.is_post_launch THEN 2300.0 / sn.n ELSE 0 END AS night_store_cost_alloc
FROM base b
JOIN rider_cost rc ON rc.hour = b.order_hour
LEFT JOIN store_night_orders sn ON sn.store_id = b.store_id AND sn.order_date = b.order_date AND b.is_night;

ALTER TABLE fct_delivered ADD COLUMN cm_before_store DOUBLE;
UPDATE fct_delivered SET cm_before_store = net_revenue - rider_cost - packaging_cost;
ALTER TABLE fct_delivered ADD COLUMN cm DOUBLE;
UPDATE fct_delivered SET cm = cm_before_store - night_store_cost_alloc;
ALTER TABLE fct_delivered ADD COLUMN cm_after_refund DOUBLE;
UPDATE fct_delivered SET cm_after_refund = cm - refund_amount;

-- Every night-enabled store x every night since launch (incl. nights with 0 orders)
CREATE OR REPLACE TABLE store_nights AS
WITH nights AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM range(DATE '2026-09-28', (SELECT max(order_date) FROM fct_delivered) + 1, INTERVAL 1 DAY) t(d)
)
SELECT s.store_id, s.city, n.night_date,
       CAST(date_diff('day', DATE '2026-08-03', n.night_date) // 7 AS INT) + 1 AS week_num,
       coalesce(o.orders, 0) AS orders,
       2300.0 AS store_cost,
       coalesce(o.orders, 0) = 0 AS is_empty
FROM stores s CROSS JOIN nights n
LEFT JOIN (SELECT store_id, order_date, count(*) orders FROM fct_delivered WHERE is_night AND is_post_launch GROUP BY ALL) o
       ON o.store_id = s.store_id AND o.order_date = n.night_date
WHERE s.night_enabled;

-- Cost of store-nights with no orders: not on any order row, so it is
-- carried here and added back in every per-order margin calculation.
CREATE OR REPLACE TABLE unabsorbed_store_cost AS
SELECT city, week_num, sum(store_cost) AS unabsorbed_cost, count(*) AS empty_store_nights
FROM store_nights WHERE is_empty GROUP BY ALL;

-- Customer-level table for repeat / experiment analysis
CREATE OR REPLACE TABLE dim_customer AS
SELECT c.customer_id, c.city, c.signup_date, e.experiment_group,
       count(o.order_id) FILTER (WHERE o.is_post_launch AND o.is_night)            AS night_orders_post,
       count(o.order_id) FILTER (WHERE o.is_post_launch AND NOT o.is_night)        AS day_orders_post,
       count(o.order_id) FILTER (WHERE NOT o.is_post_launch)                       AS orders_pre,
       coalesce(sum(o.gmv) FILTER (WHERE NOT o.is_post_launch), 0)                 AS gmv_pre,
       coalesce(sum(o.gmv) FILTER (WHERE o.is_post_launch AND o.is_night), 0)      AS night_gmv_post,
       coalesce(sum(o.cm)  FILTER (WHERE o.is_post_launch AND o.is_night), 0)      AS night_cm_post,
       coalesce(sum(o.cm_before_store) FILTER (WHERE o.is_post_launch AND o.is_night), 0) AS night_cm_before_store_post,
       coalesce(sum(o.cm)  FILTER (WHERE o.is_post_launch), 0)                     AS cm_post
FROM customers c
JOIN experiment e USING (customer_id)
LEFT JOIN fct_delivered o USING (customer_id)
GROUP BY ALL;
