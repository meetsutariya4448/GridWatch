-- 03 Monthly audit of unit strings, respondent names and value domains (authority/unit breaks).
SELECT partition AS month,
       count(*) AS rows,
       count(DISTINCT value_units) AS n_unit_strings, min(value_units) AS unit,
       count(DISTINCT respondent_name) AS n_names, min(respondent_name) AS respondent_name,
       sum(CASE WHEN value IS NULL THEN 1 ELSE 0 END) AS null_values,
       min(TRY_CAST(value AS DOUBLE)) AS min_value, max(TRY_CAST(value AS DOUBLE)) AS max_value,
       round(avg(TRY_CAST(value AS DOUBLE)), 1) AS mean_value
FROM api GROUP BY partition ORDER BY partition;
