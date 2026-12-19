-- Metrics: average_deal_size (Average deal size), sales_cycle_days (Sales cycle length)
-- Definition: average_deal_size is the mean annual recurring amount of new-business deals
-- won in the period. sales_cycle_days is the median days from creation to close of those
-- same deals (a median, because a few long deals dominate a mean). Both are anchored on
-- the close date. Open and lost deals are left out.
-- Grain: one row per period (current, prior), as set in params.
-- Reads: deals (cohort, source, created_date, close_date, amount_eur, outcome), via nb_deals.
WITH periods AS (
  SELECT 'current' AS period, cur_start AS start_date, cur_end AS end_date FROM params
  UNION ALL
  SELECT 'prior', prior_start, prior_end FROM params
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
medians AS (
  SELECT period, AVG(cycle_days) AS sales_cycle_days
  FROM ranked
  WHERE rn IN ((n + 1) / 2, (n + 2) / 2)
  GROUP BY period
),
sizes AS (
  SELECT period, COUNT(*) AS deals_won, AVG(amount_eur) AS average_deal_size_eur
  FROM won
  GROUP BY period
)
SELECT s.period, s.deals_won, s.average_deal_size_eur, m.sales_cycle_days
FROM sizes s
JOIN medians m ON m.period = s.period
ORDER BY s.period;
