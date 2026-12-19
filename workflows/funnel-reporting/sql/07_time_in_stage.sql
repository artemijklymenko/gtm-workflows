-- Metric: time_in_stage_days (Time in stage)
-- Definition: the median days spent in a stage over completed passes, from the stage
-- history. A pass is complete when the deal moved on or was lost from that stage; a pass
-- still in progress is not counted. New-business deals in mature creation months.
-- Grain: one row per stage.
-- Reads: deals (cohort, source, created_date), deal_stage_history (deal_id, change_seq, to_stage, changed_at), via nb_deals and mature_months.
WITH moves AS (
  SELECT h.deal_id, h.to_stage AS stage, h.changed_at,
         LEAD(h.changed_at) OVER (PARTITION BY h.deal_id ORDER BY h.change_seq) AS left_at
  FROM deal_stage_history h
  JOIN nb_deals d ON d.deal_id = h.deal_id
  JOIN mature_months m ON m.month_idx = d.created_month_idx
),
spans AS (
  SELECT stage, julianday(left_at) - julianday(changed_at) AS days_in_stage
  FROM moves
  WHERE left_at IS NOT NULL
),
ranked AS (
  SELECT stage, days_in_stage,
         ROW_NUMBER() OVER (PARTITION BY stage ORDER BY days_in_stage) AS rn,
         COUNT(*) OVER (PARTITION BY stage) AS n
  FROM spans
)
SELECT s.pos AS step,
       r.stage,
       MAX(r.n) AS passes,
       AVG(r.days_in_stage) AS median_days
FROM ranked r
JOIN stages s ON s.stage = r.stage
WHERE r.rn IN ((r.n + 1) / 2, (r.n + 2) / 2)
GROUP BY s.pos, r.stage
ORDER BY s.pos;
