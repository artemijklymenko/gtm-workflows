-- Metrics: win_rate_count (Win rate by count), win_rate_value (Win rate by value)
-- Definition: won deals divided by all deals created in the cohort, by count and by
-- amount (latest amount on the deal). A deal that is still open counts as not won.
-- Only mature creation months get a win rate.
-- Grain: one row per mature creation month. Pool months by adding the won and total columns.
-- Reads: deals (cohort, source, created_date, amount_eur, outcome), via nb_deals and mature_months.
SELECT m.month_start AS creation_month,
       COUNT(*) AS deals_created,
       SUM(CASE WHEN d.outcome = 'won' THEN 1 ELSE 0 END) AS deals_won,
       1.0 * SUM(CASE WHEN d.outcome = 'won' THEN 1 ELSE 0 END) / COUNT(*) AS win_rate_count,
       SUM(d.amount_eur) AS amount_created_eur,
       SUM(CASE WHEN d.outcome = 'won' THEN d.amount_eur ELSE 0 END) AS amount_won_eur,
       SUM(CASE WHEN d.outcome = 'won' THEN d.amount_eur ELSE 0 END) / SUM(d.amount_eur) AS win_rate_value
FROM mature_months m
JOIN nb_deals d ON d.created_month_idx = m.month_idx
GROUP BY m.month_start
ORDER BY m.month_start;
