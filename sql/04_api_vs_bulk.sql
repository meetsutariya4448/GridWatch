-- 04 Reconcile API hour-ending periods/values with official EIA-930 bulk files.
-- bulk(utc_end, local_end, demand_mw, demand_imputed, demand_adjusted, bulk_file); api keyed as in 01.
-- A match on UTC hour end with equal values verifies period = UTC hour END and the one-hour
-- numerical equivalence of API 'megawatthours' and bulk 'MW' (hourly-integrated) labels.
WITH keyed AS (
  SELECT strptime(period, '%Y-%m-%dT%H') AT TIME ZONE 'UTC' AS hour_end_utc,
         TRY_CAST(value AS DOUBLE) AS api_value FROM api
), j AS (
  SELECT k.hour_end_utc, k.api_value, b.demand_mw, b.demand_adjusted, b.demand_imputed, b.bulk_file
  FROM keyed k LEFT JOIN bulk b ON b.utc_end = k.hour_end_utc
)
SELECT
  count(*) AS api_rows,
  count(demand_mw) + sum(CASE WHEN demand_mw IS NULL AND bulk_file IS NOT NULL THEN 1 ELSE 0 END) AS joined_rows,
  sum(CASE WHEN bulk_file IS NULL THEN 1 ELSE 0 END) AS api_rows_without_bulk_row,
  sum(CASE WHEN api_value = demand_mw THEN 1 ELSE 0 END) AS equal_to_demand_mw,
  sum(CASE WHEN api_value = demand_adjusted THEN 1 ELSE 0 END) AS equal_to_demand_adjusted,
  sum(CASE WHEN api_value IS NULL AND demand_adjusted IS NULL THEN 1 ELSE 0 END) AS both_null_adjusted,
  sum(CASE WHEN api_value IS DISTINCT FROM demand_adjusted THEN 1 ELSE 0 END) AS differ_from_adjusted,
  sum(CASE WHEN demand_imputed IS NOT NULL THEN 1 ELSE 0 END) AS bulk_imputed_flags,
  max(abs(api_value - demand_adjusted)) AS max_abs_diff_adjusted
FROM j;
