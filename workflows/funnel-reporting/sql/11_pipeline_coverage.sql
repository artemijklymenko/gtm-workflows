-- Metric: pipeline_coverage (Pipeline coverage against quota)
-- Definition: open pipeline with an expected close date in the next calendar quarter,
-- divided by one quarter of the annual quota. Every open deal counts, whatever its source
-- or cohort, because all of them compete for the same quota. The quota file has no figures
-- for next year, so this year's quota carries forward (an assumption).
-- Grain: one row for the whole pack.
-- Reads: deals (outcome, amount_eur, close_date as the expected close date of an open deal), reps (annual_quota_eur).
WITH pipeline AS (
  SELECT SUM(d.amount_eur) AS open_pipeline_eur
  FROM deals d
  CROSS JOIN params p
  WHERE d.outcome = 'open'
    AND d.close_date BETWEEN p.next_q_start AND p.next_q_end
),
quota AS (
  SELECT SUM(r.annual_quota_eur) / MAX(p.quarters_per_year) AS quarterly_quota_eur
  FROM reps r
  CROSS JOIN params p
  WHERE r.annual_quota_eur IS NOT NULL AND r.annual_quota_eur > 0
)
SELECT COALESCE(pl.open_pipeline_eur, 0) AS open_pipeline_eur,
       q.quarterly_quota_eur,
       COALESCE(pl.open_pipeline_eur, 0) / q.quarterly_quota_eur AS coverage_ratio
FROM pipeline pl
CROSS JOIN quota q;
