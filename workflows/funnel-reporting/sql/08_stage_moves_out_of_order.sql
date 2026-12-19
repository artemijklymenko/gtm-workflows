-- Metric: stage_moves_out_of_order (Skipped and backward stage moves)
-- Definition: moves in the stage history that skip a stage, go back, or repeat the same
-- stage. Moves to or from Closed Lost are not counted, because a deal can be lost from
-- any stage. New-business deals in mature creation months.
-- Grain: one row for the whole pack, with a count per kind of move.
-- Reads: deals (cohort, source, created_date), deal_stage_history (deal_id, change_seq, from_stage, to_stage), via nb_deals and mature_months.
WITH moves AS (
  SELECT f.pos AS from_pos, t.pos AS to_pos
  FROM deal_stage_history h
  JOIN nb_deals d ON d.deal_id = h.deal_id
  JOIN mature_months m ON m.month_idx = d.created_month_idx
  JOIN stages f ON f.stage = h.from_stage
  JOIN stages t ON t.stage = h.to_stage
)
SELECT COALESCE(SUM(CASE WHEN to_pos > from_pos + 1 THEN 1 ELSE 0 END), 0) AS skipped,
       COALESCE(SUM(CASE WHEN to_pos < from_pos THEN 1 ELSE 0 END), 0) AS backward,
       COALESCE(SUM(CASE WHEN to_pos = from_pos THEN 1 ELSE 0 END), 0) AS repeated
FROM moves;
