-- Metric: source_mix (Source mix)
-- Definition: the share of new-business opportunities created in the period that came
-- from each source. Expansion is not a channel, so it is left out.
-- Grain: one row per period (current, prior) and source.
-- Reads: deals (cohort, source, created_date), via the view nb_deals.
WITH periods AS (
  SELECT 'current' AS period, cur_start AS start_date, cur_end AS end_date FROM params
  UNION ALL
  SELECT 'prior', prior_start, prior_end FROM params
),
counts AS (
  SELECT p.period, s.source, COUNT(d.deal_id) AS opportunities
  FROM periods p
  CROSS JOIN sources s
  LEFT JOIN nb_deals d
    ON d.source = s.source AND d.created_date BETWEEN p.start_date AND p.end_date
  GROUP BY p.period, s.source
)
SELECT period,
       source,
       opportunities,
       1.0 * opportunities / SUM(opportunities) OVER (PARTITION BY period) AS share
FROM counts
ORDER BY period, source;
