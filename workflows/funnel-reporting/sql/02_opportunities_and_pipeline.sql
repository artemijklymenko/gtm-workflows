-- Metrics: opportunities_created (Opportunities created), pipeline_created (Pipeline created)
-- Definition: opportunities_created is the number of new-business deals created in the
-- period. pipeline_created is the annual recurring amount on the first stage-history
-- row of those deals, so later revisions of the amount never move an old month.
-- Grain: one row per period (current, prior), as set in params.
-- Reads: deals (cohort, source, created_date), deal_stage_history (deal_id, change_seq, amount_eur).
WITH first_move AS (
  SELECT h.deal_id, h.amount_eur
  FROM deal_stage_history h
  WHERE h.change_seq = (SELECT MIN(h2.change_seq) FROM deal_stage_history h2 WHERE h2.deal_id = h.deal_id)
),
periods AS (
  SELECT 'current' AS period, cur_start AS start_date, cur_end AS end_date FROM params
  UNION ALL
  SELECT 'prior', prior_start, prior_end FROM params
)
SELECT p.period,
       COUNT(d.deal_id) AS opportunities_created,
       COALESCE(SUM(f.amount_eur), 0) AS pipeline_created_eur
FROM periods p
LEFT JOIN nb_deals d ON d.created_date BETWEEN p.start_date AND p.end_date
LEFT JOIN first_move f ON f.deal_id = d.deal_id
GROUP BY p.period
ORDER BY p.period;
