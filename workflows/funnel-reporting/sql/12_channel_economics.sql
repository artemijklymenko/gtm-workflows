-- Metrics: cost_per_opportunity, cost_per_won_deal, payback_months
-- Definition: cost_per_opportunity is channel spend divided by opportunities created from
-- the source over the same creation months. cost_per_won_deal is the same spend divided by
-- deals won from those months. payback_months is cost per won deal divided by the monthly
-- gross profit of an average won deal (average amount over 12, times the gross margin).
-- Only mature months where the source has exactly one clean spend value are used: a
-- missing, negative, empty or conflicting spend row drops that source and month. Repeats
-- with the same value count once. Spend is channel cost only.
-- Grain: one row per source.
-- Reads: channel_spend (month, source, spend_eur; spend_eur is empty when the value was not a number), deals (cohort, source, created_date, amount_eur, outcome), via nb_deals and mature_months.
WITH spend_check AS (
  SELECT source, month,
         SUM(CASE WHEN spend_eur IS NULL OR spend_eur < 0 THEN 1 ELSE 0 END) AS bad_rows,
         MIN(spend_eur) AS lowest,
         MAX(spend_eur) AS highest
  FROM channel_spend
  GROUP BY source, month
),
clean_spend AS (
  SELECT source, month, lowest AS spend_eur
  FROM spend_check
  WHERE bad_rows = 0 AND lowest = highest
),
usable AS (
  SELECT s.source, m.month_idx, c.spend_eur
  FROM sources s
  CROSS JOIN mature_months m
  JOIN clean_spend c ON c.source = s.source AND c.month = m.month_start
),
spend_by_source AS (
  SELECT source, COUNT(*) AS months_used, SUM(spend_eur) AS spend_eur
  FROM usable
  GROUP BY source
),
deals_by_source AS (
  SELECT u.source,
         COUNT(d.deal_id) AS opportunities,
         SUM(CASE WHEN d.outcome = 'won' THEN 1 ELSE 0 END) AS won_deals,
         SUM(CASE WHEN d.outcome = 'won' THEN d.amount_eur ELSE 0 END) AS won_amount_eur
  FROM usable u
  JOIN nb_deals d ON d.source = u.source AND d.created_month_idx = u.month_idx
  GROUP BY u.source
)
SELECT s.source,
       s.months_used,
       s.spend_eur,
       d.opportunities,
       d.won_deals,
       s.spend_eur / d.opportunities AS cost_per_opportunity_eur,
       s.spend_eur / d.won_deals AS cost_per_won_deal_eur,
       (s.spend_eur / d.won_deals) / ((d.won_amount_eur / d.won_deals) / 12 * p.gross_margin) AS payback_months
FROM spend_by_source s
JOIN deals_by_source d ON d.source = s.source
CROSS JOIN params p
ORDER BY s.source;
