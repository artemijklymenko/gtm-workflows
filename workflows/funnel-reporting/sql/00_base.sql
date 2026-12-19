-- BASE LAYER (not a metric). Shared views that every metric file reads.
--
-- Run this first. It creates views only, so it changes no data.
-- It reads the tables: deals, deal_stage_history, channel_spend, reps.
--
-- The values in `params` repeat config.yaml (as-of date, periods, maturity rule,
-- margin). A test checks that they match the Python configuration.
-- Dates are stored as ISO text (YYYY-MM-DD). The only dialect-specific spots are
-- the day arithmetic (julianday here, DATEDIFF or DATE_ADD in a warehouse) and
-- the month keys built with substr.

CREATE VIEW params AS
SELECT
  '2026-11-30' AS as_of,
  '2025-12-01' AS window_start,
  '2026-09-01' AS cur_start,   '2026-11-30' AS cur_end,
  '2026-06-01' AS prior_start, '2026-08-31' AS prior_end,
  '2027-01-01' AS next_q_start, '2027-03-31' AS next_q_end,
  9 AS maturity_pct_num, 10 AS maturity_pct_den,   -- 90th percentile
  60 AS maturity_floor_days,
  0.75 AS gross_margin,
  4 AS quarters_per_year;

-- Funnel position of each stage. Closed Lost is an exit, so it has no position.
CREATE VIEW stages AS
SELECT 'Discovery' AS stage, 0 AS pos UNION ALL
SELECT 'Qualified', 1 UNION ALL
SELECT 'Solution Fit', 2 UNION ALL
SELECT 'Proposal', 3 UNION ALL
SELECT 'Negotiation', 4 UNION ALL
SELECT 'Closed Won', 5;

CREATE VIEW sources AS
SELECT 'inbound' AS source UNION ALL
SELECT 'outbound_sdr' UNION ALL
SELECT 'partner';

-- New-business deals: in-window cohort, three sales-led sources. Expansion is left out.
CREATE VIEW nb_deals AS
SELECT d.*,
       CAST(substr(d.created_date, 1, 4) AS INTEGER) * 12 + CAST(substr(d.created_date, 6, 2) AS INTEGER) AS created_month_idx
FROM deals d
WHERE d.cohort = 'in_window'
  AND d.source IN (SELECT source FROM sources);

-- One row per creation month in the window, with the month's last day as a day number.
CREATE VIEW months AS
WITH RECURSIVE m(idx) AS (
  SELECT CAST(substr(window_start, 1, 4) AS INTEGER) * 12 + CAST(substr(window_start, 6, 2) AS INTEGER) FROM params
  UNION ALL
  SELECT idx + 1 FROM m
  WHERE idx < (SELECT CAST(substr(as_of, 1, 4) AS INTEGER) * 12 + CAST(substr(as_of, 6, 2) AS INTEGER) FROM params)
),
parts AS (
  SELECT idx,
         (idx - 1) / 12 AS yr,
         (idx - 1) % 12 + 1 AS mo
  FROM m
)
SELECT idx AS month_idx,
       yr || '-' || CASE WHEN mo < 10 THEN '0' || mo ELSE '' || mo END || '-01' AS month_start,
       julianday(
         (yr + CASE WHEN mo = 12 THEN 1 ELSE 0 END) || '-' ||
         CASE WHEN mo = 12 THEN '01' WHEN mo + 1 < 10 THEN '0' || (mo + 1) ELSE '' || (mo + 1) END || '-01'
       ) - 1 AS month_end_day
FROM parts;

-- Maturity age: the 90th percentile (nearest rank) of days from creation to close
-- over resolved new-business deals, never below the floor.
CREATE VIEW maturity AS
WITH resolved AS (
  SELECT CAST(ROUND(julianday(close_date) - julianday(created_date)) AS INTEGER) AS cycle_days
  FROM nb_deals
  WHERE outcome <> 'open'
),
ranked AS (
  SELECT cycle_days,
         ROW_NUMBER() OVER (ORDER BY cycle_days) AS rn,
         COUNT(*) OVER () AS n
  FROM resolved
)
SELECT CASE WHEN r.cycle_days > p.maturity_floor_days THEN r.cycle_days ELSE p.maturity_floor_days END AS maturity_age_days
FROM ranked r
CROSS JOIN params p
WHERE r.rn = (p.maturity_pct_num * r.n + p.maturity_pct_den - 1) / p.maturity_pct_den;

-- A creation month is mature when its last day plus the maturity age is on or before the as-of date.
CREATE VIEW mature_months AS
SELECT m.month_idx, m.month_start
FROM months m
CROSS JOIN maturity t
CROSS JOIN params p
WHERE m.month_end_day + t.maturity_age_days <= julianday(p.as_of);

-- Highest funnel position each deal ever reached (Closed Lost does not count).
CREATE VIEW deal_reach AS
SELECT h.deal_id, MAX(s.pos) AS reached
FROM deal_stage_history h
JOIN stages s ON s.stage = h.to_stage
GROUP BY h.deal_id;
