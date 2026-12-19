-- Metric: stage_conversion (Stage-to-stage conversion)
-- Definition: deals that reached the next stage divided by deals that reached this stage.
-- "Reached" is the highest stage ever recorded, so a skipped or repeated stage cannot
-- push a figure past 100 percent. The last step is Negotiation to Closed Won. Closed
-- Lost is an exit, not a stage. Mature creation months only, pooled.
-- Grain: one row per stage step (Discovery to Qualified, ..., Negotiation to Closed Won).
-- Reads: deals (cohort, source, created_date), deal_stage_history (deal_id, to_stage), via nb_deals, deal_reach and mature_months.
SELECT s.pos AS step,
       s.stage AS from_stage,
       SUM(CASE WHEN r.reached >= s.pos THEN 1 ELSE 0 END) AS deals_reached,
       SUM(CASE WHEN r.reached >= s.pos + 1 THEN 1 ELSE 0 END) AS deals_advanced,
       1.0 * SUM(CASE WHEN r.reached >= s.pos + 1 THEN 1 ELSE 0 END)
           / SUM(CASE WHEN r.reached >= s.pos THEN 1 ELSE 0 END) AS conversion
FROM stages s
CROSS JOIN (
  SELECT dr.reached
  FROM nb_deals d
  JOIN mature_months m ON m.month_idx = d.created_month_idx
  JOIN deal_reach dr ON dr.deal_id = d.deal_id
) r
WHERE s.pos < 5
GROUP BY s.pos, s.stage
ORDER BY s.pos;
