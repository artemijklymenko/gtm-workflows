-- Metric: maturity_age_days (Maturity age)
-- Definition: the 90th percentile of days from creation to close over resolved
-- (won or lost) new-business deals, never below 60 days. A creation month is
-- mature when its last day plus this age is on or before the as-of date.
-- Grain: one row for the whole pack.
-- Reads: deals (cohort, source, outcome, created_date, close_date), via the view nb_deals.
SELECT maturity_age_days
FROM maturity;
