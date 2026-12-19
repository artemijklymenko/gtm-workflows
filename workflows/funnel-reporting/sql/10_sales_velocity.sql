-- Metric: sales_velocity (Sales velocity)
-- Definition: opportunities created per day, times win rate by count, times average deal
-- size, divided by median cycle days, in EUR per day. Opportunities, deal size and cycle
-- come from the period. The win rate is pooled over all mature creation months and is the
-- same for both periods. It mixes date anchors, so it has no change call of its own.
-- Grain: one row per period (current, prior), as set in params.
-- Reads: deals (cohort, source, created_date, close_date, amount_eur, outcome), via nb_deals and mature_months.
WITH periods AS (
  SELECT 'current' AS period, cur_start AS start_date, cur_end AS end_date FROM params
  UNION ALL
  SELECT 'prior', prior_start, prior_end FROM params
),
opps AS (
  SELECT p.period,
         1.0 * COUNT(d.deal_id) / (julianday(p.end_date) - julianday(p.start_date) + 1) AS opps_per_day
  FROM periods p
  LEFT JOIN nb_deals d ON d.created_date BETWEEN p.start_date AND p.end_date
  GROUP BY p.period, p.start_date, p.end_date
),
pooled AS (
  SELECT 1.0 * SUM(CASE WHEN d.outcome = 'won' THEN 1 ELSE 0 END) / COUNT(*) AS win_rate_count
  FROM nb_deals d
  JOIN mature_months m ON m.month_idx = d.created_month_idx
),
won AS (
  SELECT p.period, d.amount_eur,
         CAST(ROUND(julianday(d.close_date) - julianday(d.created_date)) AS INTEGER) AS cycle_days
  FROM periods p
  JOIN nb_deals d
    ON d.outcome = 'won' AND d.close_date BETWEEN p.start_date AND p.end_date
),
ranked AS (
  SELECT period, cycle_days,
         ROW_NUMBER() OVER (PARTITION BY period ORDER BY cycle_days) AS rn,
         COUNT(*) OVER (PARTITION BY period) AS n
  FROM won
),
cycle AS (
  SELECT period, AVG(cycle_days) AS median_cycle_days
  FROM ranked
  WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
  GROUP BY period
),
size AS (
  SELECT period, AVG(amount_eur) AS average_deal_size_eur
  FROM won
  GROUP BY period
)
SELECT o.period,
       o.opps_per_day * w.win_rate_count * z.average_deal_size_eur / c.median_cycle_days AS sales_velocity_eur_per_day
FROM opps o
CROSS JOIN pooled w
JOIN size z ON z.period = o.period
JOIN cycle c ON c.period = o.period
ORDER BY o.period;
