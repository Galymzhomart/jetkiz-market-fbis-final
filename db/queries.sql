-- Jetkiz Delivery: business SQL queries (SQLite)
-- Run all queries with:  python db/run_queries.py
-- Each query starts with "-- Q<n>:" and a "Business question:" comment.

-- Q1: Average delivery time by zone and day part
-- Business question: In which zones and at what time of day is delivery slowest?
SELECT z.name AS zone,
       CASE WHEN CAST(strftime('%H', o.created_at) AS INTEGER) IN (12, 13) THEN 'lunch peak'
            WHEN CAST(strftime('%H', o.created_at) AS INTEGER) BETWEEN 18 AND 20 THEN 'evening peak'
            ELSE 'off-peak' END                       AS day_part,
       COUNT(*)                                       AS delivered_orders,
       ROUND(AVG(d.delivery_minutes), 1)              AS avg_delivery_min
FROM orders o
JOIN deliveries d ON d.order_id = o.order_id
JOIN zones z      ON z.zone_id = o.zone_id
WHERE o.status = 'delivered'
GROUP BY z.name, day_part
ORDER BY avg_delivery_min DESC
LIMIT 10;

-- Q2: Late deliveries by reason
-- Business question: What are the main reasons for late deliveries, and how big is the address problem?
SELECT d.delay_reason,
       COUNT(*)                                                                 AS late_orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                       AS pct_of_late,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM orders WHERE status = 'delivered'), 1) AS pct_of_all_delivered
FROM deliveries d
WHERE d.is_late = 1
GROUP BY d.delay_reason
ORDER BY late_orders DESC;

-- Q3: Address problems by zone and order channel
-- Business question: Where should we make a map pin and address details mandatory first?
SELECT z.name                                                              AS zone,
       z.area_type,
       ROUND(100.0 * AVG(COALESCE(d.issue_reported, '') = 'address_issue'), 1)           AS pct_address_issue,
       ROUND(100.0 * AVG(CASE WHEN o.channel = 'phone' THEN COALESCE(d.issue_reported, '') = 'address_issue' END), 1) AS pct_issue_phone,
       ROUND(100.0 * AVG(CASE WHEN o.channel = 'app'   THEN COALESCE(d.issue_reported, '') = 'address_issue' END), 1) AS pct_issue_app
FROM orders o
JOIN deliveries d ON d.order_id = o.order_id
JOIN zones z      ON z.zone_id = o.zone_id
WHERE o.status = 'delivered'
GROUP BY z.name, z.area_type
ORDER BY pct_address_issue DESC;

-- Q4: Late rate by partner (restaurant delay)
-- Business question: Which partners make our deliveries late, so we can review terms with them?
SELECT p.name                                                        AS partner,
       p.avg_prep_min,
       COUNT(*)                                                      AS delivered_orders,
       ROUND(100.0 * AVG(d.is_late), 1)                              AS late_pct,
       ROUND(100.0 * AVG(d.delay_reason = 'restaurant_delay'), 1)    AS restaurant_delay_pct
FROM orders o
JOIN deliveries d ON d.order_id = o.order_id
JOIN partners p   ON p.partner_id = o.partner_id
WHERE o.status = 'delivered'
GROUP BY p.partner_id
HAVING COUNT(*) >= 100
ORDER BY restaurant_delay_pct DESC
LIMIT 8;

-- Q5: Repeat customers and the effect of a late first order
-- Business question: Do customers come back less often after a late first delivery?
WITH first_orders AS (
    SELECT o.customer_id, MIN(o.order_id) AS first_order_id
    FROM orders o
    WHERE o.status = 'delivered'
    GROUP BY o.customer_id
), per_customer AS (
    SELECT f.customer_id,
           d.is_late AS first_order_late,
           (SELECT COUNT(*) FROM orders o2 WHERE o2.customer_id = f.customer_id AND o2.status = 'delivered') AS delivered_orders
    FROM first_orders f
    JOIN deliveries d ON d.order_id = f.first_order_id
)
SELECT CASE first_order_late WHEN 1 THEN 'first order late' ELSE 'first order on time' END AS first_experience,
       COUNT(*)                                         AS customers,
       ROUND(100.0 * AVG(delivered_orders >= 2), 1)     AS repeat_rate_pct,
       ROUND(AVG(delivered_orders), 2)                  AS avg_orders_per_customer
FROM per_customer
GROUP BY first_order_late;

-- Q6: Courier workload (fairness and utilization)
-- Business question: Is work shared fairly between couriers, and how many orders per hour do they really do?
WITH hours AS (
    SELECT courier_id, SUM(end_hour - start_hour) AS shift_hours
    FROM courier_shifts
    WHERE courier_id IS NOT NULL AND source = 'manual'
    GROUP BY courier_id
), work AS (
    SELECT courier_id, COUNT(*) AS delivered
    FROM deliveries
    WHERE delivered_at IS NOT NULL
    GROUP BY courier_id
), per_courier AS (
    SELECT c.vehicle_type, h.shift_hours, w.delivered, 1.0 * w.delivered / h.shift_hours AS oph
    FROM couriers c
    JOIN hours h ON h.courier_id = c.courier_id
    JOIN work  w ON w.courier_id = c.courier_id
)
SELECT vehicle_type,
       COUNT(*)                                       AS couriers,
       SUM(shift_hours)                               AS shift_hours,
       SUM(delivered)                                 AS delivered,
       ROUND(1.0 * SUM(delivered) / SUM(shift_hours), 2) AS orders_per_hour,
       ROUND(MIN(oph), 2)                             AS min_orders_per_hour,
       ROUND(MAX(oph), 2)                             AS max_orders_per_hour,
       MIN(delivered)                                 AS min_orders_per_courier,
       MAX(delivered)                                 AS max_orders_per_courier
FROM per_courier
GROUP BY vehicle_type
ORDER BY orders_per_hour DESC;

-- Q7: Revenue by channel and zone
-- Business question: Which channels and zones bring the most revenue (basket + delivery fee)?
SELECT o.channel,
       z.name                                                      AS zone,
       COUNT(*)                                                    AS delivered_orders,
       SUM(o.items_total_kzt + o.delivery_fee_kzt)                 AS revenue_kzt,
       ROUND(AVG(o.items_total_kzt + o.delivery_fee_kzt))          AS avg_check_kzt
FROM orders o
JOIN zones z ON z.zone_id = o.zone_id
WHERE o.status = 'delivered'
GROUP BY o.channel, z.name
ORDER BY revenue_kzt DESC
LIMIT 10;

-- Q8: Cancellations by reason and hour
-- Business question: Why and when do customers cancel orders?
SELECT o.cancel_reason,
       COUNT(*)                                                                         AS cancelled_orders,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM orders WHERE status IN ('delivered', 'cancelled')), 2) AS pct_of_closed_orders,
       SUM(CAST(strftime('%H', o.created_at) AS INTEGER) IN (12, 13, 18, 19, 20))      AS in_peak_hours
FROM orders o
WHERE o.status = 'cancelled'
GROUP BY o.cancel_reason
ORDER BY cancelled_orders DESC;

-- Q9: Effect of lateness and address problems on rating
-- Business question: How much do late deliveries and address problems hurt customer ratings?
SELECT CASE WHEN d.is_late = 1 AND d.delay_reason = 'address_issue' THEN 'late - address issue'
            WHEN d.is_late = 1 THEN 'late - other reason'
            ELSE 'on time' END               AS delivery_result,
       COUNT(*)                              AS reviews,
       ROUND(AVG(r.rating), 2)               AS avg_rating,
       ROUND(100.0 * AVG(r.rating <= 2), 1)  AS pct_low_ratings
FROM reviews r
JOIN deliveries d ON d.order_id = r.order_id
GROUP BY delivery_result
ORDER BY avg_rating DESC;

-- Q10: Orders by hour of day and weekday (input for shift planning)
-- Business question: How many couriers do we need in each hour? (demand pattern for the forecast)
SELECT CAST(strftime('%H', created_at) AS INTEGER)                        AS hour,
       ROUND(SUM(CAST(strftime('%w', created_at) AS INTEGER) BETWEEN 1 AND 5) / 65.0, 1) AS avg_orders_weekday,
       ROUND(SUM(CAST(strftime('%w', created_at) AS INTEGER) IN (0, 6)) / 26.0, 1)       AS avg_orders_weekend,
       ROUND(COUNT(*) / 91.0 / 3.0, 1)                                    AS couriers_needed_at_3_per_hour
FROM orders
WHERE status != 'new' AND created_at < '2026-12-01'
GROUP BY hour
ORDER BY hour;
