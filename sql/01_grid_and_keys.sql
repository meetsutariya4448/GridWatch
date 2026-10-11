-- 01 Expected UTC hour-end grid versus acquired keys.
-- Inputs (registered by gridwatch.quality): api(period, respondent, type, value, value_units, partition),
--   grid(hour_end_utc) = every expected hour end, inclusive range from protocol.yaml.
-- Output: one row summarising slot counts, distinct keys, duplicates, absent and extra keys.
WITH keyed AS (
  SELECT strptime(period, '%Y-%m-%dT%H') AT TIME ZONE 'UTC' AS hour_end_utc, *
  FROM api
), dup AS (
  SELECT respondent, type, hour_end_utc, count(*) AS n, count(DISTINCT value) AS n_values
  FROM keyed GROUP BY ALL HAVING count(*) > 1
)
SELECT
  (SELECT count(*) FROM grid)                                       AS expected_slots,
  (SELECT count(*) FROM keyed)                                      AS returned_rows,
  (SELECT count(DISTINCT (respondent, type, hour_end_utc)) FROM keyed) AS distinct_keys,
  (SELECT count(*) FROM dup)                                        AS duplicate_keys,
  (SELECT count(*) FROM dup WHERE n_values > 1)                     AS conflicting_duplicate_keys,
  (SELECT count(*) FROM grid g ANTI JOIN keyed k USING (hour_end_utc)) AS absent_slots,
  (SELECT count(*) FROM keyed k ANTI JOIN grid g USING (hour_end_utc)) AS extra_keys;
