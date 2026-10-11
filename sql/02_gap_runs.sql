-- 02 Runs of consecutive invalid hours (absent, null, non-numeric or non-positive), via window functions.
-- Input: src(hour_end_utc, status) on the full expected grid; status = 'valid' or a reason.
-- Gaps-and-islands: consecutive invalid hours share (row_number - invalid_row_number).
WITH s AS (
  SELECT hour_end_utc, status,
         row_number() OVER (ORDER BY hour_end_utc) AS rn,
         row_number() OVER (PARTITION BY status = 'valid' ORDER BY hour_end_utc) AS rn_grp
  FROM src
)
SELECT min(hour_end_utc) AS run_start_utc, max(hour_end_utc) AS run_end_utc,
       count(*) AS hours, string_agg(DISTINCT status, ',') AS statuses
FROM s WHERE status <> 'valid'
GROUP BY rn - rn_grp
ORDER BY run_start_utc;
