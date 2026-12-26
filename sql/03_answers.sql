-- 03_answers.sql: the 12 business questions.
-- Each block starts with "-- @Qn <title>"; run_pipeline.py runs every
-- block and writes outputs/answers.md + outputs/answers_qn.csv.
-- Conventions: Night = IST hour 00:00-03:59; since launch = >= 2026-09-28 00:00 IST;
-- cleaned, delivered orders (fct_delivered) unless the question is about raw rows.

-- @Q1 Delivered orders after cleaning (all 16 weeks)
SELECT count(*) AS delivered_orders FROM fct_delivered;

-- @Q2 Net GMV (GMV less refunds) by city since launch, ranked
SELECT city, round(sum(gmv), 2) AS gmv, round(sum(refund_amount), 2) AS refunds,
       round(sum(gmv) - sum(refund_amount), 2) AS net_gmv,
       rank() OVER (ORDER BY sum(gmv) - sum(refund_amount) DESC) AS rnk
FROM fct_delivered WHERE is_post_launch
GROUP BY city ORDER BY net_gmv DESC;

-- @Q3 Share of orders since launch that are night orders (%)
SELECT count(*) FILTER (WHERE is_night) AS night_orders, count(*) AS all_orders,
       round(100.0 * count(*) FILTER (WHERE is_night) / count(*), 2) AS night_share_pct
FROM fct_delivered WHERE is_post_launch;

-- @Q4 Average order value (GMV), night and day, since launch
SELECT day_night, count(*) AS orders, round(avg(gmv), 2) AS aov_gmv
FROM fct_delivered WHERE is_post_launch GROUP BY 1 ORDER BY 1 DESC;

-- @Q5 On time % (delivered within promised minutes), night and day, since launch
SELECT day_night, round(100.0 * avg(on_time::INT), 2) AS on_time_pct, count(*) AS orders
FROM fct_delivered WHERE is_post_launch GROUP BY 1 ORDER BY 1 DESC;

-- @Q6 Contribution margin per order, night and day, since launch (empty store nights included)
WITH o AS (
    SELECT day_night, count(*) AS orders, sum(net_revenue) AS net_revenue, sum(rider_cost) AS rider,
           sum(packaging_cost) AS packaging, sum(night_store_cost_alloc) AS store_alloc, sum(cm) AS cm_alloc
    FROM fct_delivered WHERE is_post_launch GROUP BY 1
), empty AS (SELECT coalesce(sum(unabsorbed_cost), 0) AS c FROM unabsorbed_store_cost)
SELECT day_night, orders,
       round(net_revenue / orders, 2)                                                  AS net_revenue_per_order,
       round(rider / orders, 2)                                                        AS rider_per_order,
       round(packaging / orders, 2)                                                    AS packaging_per_order,
       round((store_alloc + CASE WHEN day_night = 'Night' THEN empty.c ELSE 0 END) / orders, 2) AS store_cost_per_order,
       round((cm_alloc - CASE WHEN day_night = 'Night' THEN empty.c ELSE 0 END) / orders, 2)    AS cm_per_order
FROM o, empty ORDER BY 1 DESC;

-- @Q7 City with the most negative contribution margin per night order
WITH o AS (SELECT city, count(*) n, sum(cm) cm FROM fct_delivered WHERE is_post_launch AND is_night GROUP BY 1),
     e AS (SELECT city, sum(unabsorbed_cost) c FROM unabsorbed_store_cost GROUP BY 1)
SELECT o.city, o.n AS night_orders, round((o.cm - coalesce(e.c, 0)) / o.n, 2) AS cm_per_night_order
FROM o LEFT JOIN e USING (city) ORDER BY cm_per_night_order ASC;

-- @Q8 Night repeat rate: % of night customers since launch with 2 or more night orders
WITH c AS (SELECT customer_id, count(*) n FROM fct_delivered WHERE is_post_launch AND is_night GROUP BY 1)
SELECT count(*) AS night_customers, count(*) FILTER (WHERE n >= 2) AS repeaters,
       round(100.0 * count(*) FILTER (WHERE n >= 2) / count(*), 2) AS night_repeat_rate_pct
FROM c;

-- @Q9 Refund rate (refunded GMV as % of GMV), night and day, since launch
SELECT day_night, round(sum(refund_amount), 2) AS refunded_gmv, round(sum(gmv), 2) AS gmv,
       round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct,
       round(100.0 * avg(is_refunded::INT), 2) AS pct_orders_refunded
FROM fct_delivered WHERE is_post_launch GROUP BY 1 ORDER BY 1 DESC;

-- @Q10 Duplicate order rows removed
SELECT sum((rn > 1)::INT) AS duplicate_rows_removed,
       sum((rn > 1 AND NOT is_refund_row)::INT) AS of_which_order_rows,
       sum((rn > 1 AND is_refund_row)::INT) AS of_which_refund_rows,
       (SELECT count(*) FROM raw_orders) - (SELECT count(*) FROM (SELECT DISTINCT * EXCLUDE (raw_row_id) FROM raw_orders)) AS of_which_exact_copies,
       sum((rn > 1 AND is_test)::INT) AS of_which_test_rows
FROM dedup_ranked;

-- @Q11 Raw rows with timestamps in UTC
SELECT count(*) FILTER (WHERE created_at LIKE '%Z') AS raw_rows_utc, count(*) AS raw_rows,
       count(*) FILTER (WHERE created_at LIKE '%Z' AND lower(is_test) <> 'true') AS utc_rows_excl_test
FROM raw_orders;

-- @Q12 Experiment: night orders per assigned user since launch, free delivery and control, % lift
WITH g AS (
    SELECT experiment_group, count(*) AS assigned_users, sum(night_orders_post) AS night_orders
    FROM dim_customer GROUP BY 1
)
SELECT experiment_group, assigned_users, night_orders,
       round(night_orders / assigned_users, 4) AS night_orders_per_user,
       round(100.0 * ((night_orders / assigned_users) /
             (SELECT night_orders / assigned_users FROM g WHERE experiment_group = 'control') - 1), 2) AS lift_pct
FROM g ORDER BY 1 DESC;
