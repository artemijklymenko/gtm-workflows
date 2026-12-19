-- Metric: cohort_won_share (Cohort won share by age)
-- Definition: deals created in a month that were won by the end of a later month,
-- divided by deals created in that month. Not a win rate: it exists for the cohort
-- table and to show why an immature cohort looks poor. Ages that have not happened
-- yet are left out of the result (blank in the pack).
-- Grain: one row per creation month and age in months (0 to 11).
-- Reads: deals (cohort, source, created_date, close_date, outcome), via nb_deals.
WITH ages AS (
  SELECT 0 AS age UNION ALL SELECT 1 UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL
  SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL
  SELECT 8 UNION ALL SELECT 9 UNION ALL SELECT 10 UNION ALL SELECT 11
),
cohorts AS (
  SELECT m.month_idx, m.month_start, COUNT(d.deal_id) AS deals_created
  FROM months m
  JOIN nb_deals d ON d.created_month_idx = m.month_idx
  GROUP BY m.month_idx, m.month_start
),
as_of_month AS (
  SELECT CAST(substr(as_of, 1, 4) AS INTEGER) * 12 + CAST(substr(as_of, 6, 2) AS INTEGER) AS idx FROM params
)
SELECT c.month_start AS creation_month,
       a.age AS age_months,
       c.deals_created,
       SUM(CASE WHEN d.outcome = 'won'
                 AND d.close_date <= (SELECT as_of FROM params)
                 AND CAST(substr(d.close_date, 1, 4) AS INTEGER) * 12 + CAST(substr(d.close_date, 6, 2) AS INTEGER)
                     <= c.month_idx + a.age
                THEN 1 ELSE 0 END) AS deals_won,
       1.0 * SUM(CASE WHEN d.outcome = 'won'
                 AND d.close_date <= (SELECT as_of FROM params)
                 AND CAST(substr(d.close_date, 1, 4) AS INTEGER) * 12 + CAST(substr(d.close_date, 6, 2) AS INTEGER)
                     <= c.month_idx + a.age
                THEN 1 ELSE 0 END) / c.deals_created AS won_share
FROM cohorts c
CROSS JOIN ages a
CROSS JOIN as_of_month x
JOIN nb_deals d ON d.created_month_idx = c.month_idx
WHERE c.month_idx + a.age <= x.idx
GROUP BY c.month_start, a.age, c.deals_created
ORDER BY c.month_start, a.age;
