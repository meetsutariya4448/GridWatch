-- 06 Independent daily-path aggregation from the immutable forecast ledger (Python-free check).
-- Inputs: ledger(config_id, origin_utc, step, target_end_utc, point); actuals(hour_end_utc, demand_mwh);
-- origins_sel(origin_utc). Output per config: origins, targets, origin-weighted MAE, RMSE, WAPE, bias.
WITH s AS (
  SELECT l.config_id, l.origin_utc, l.point - a.demand_mwh AS e, abs(a.demand_mwh) AS aa
  FROM ledger l JOIN actuals a ON a.hour_end_utc = l.target_end_utc
  WHERE l.step BETWEEN 25 AND 48 AND l.origin_utc IN (SELECT origin_utc FROM origins_sel)
), d AS (
  SELECT config_id, origin_utc, avg(abs(e)) AS mae, sum(e * e) AS sse, count(*) AS n,
         sum(abs(e)) AS ae, sum(aa) AS aa, avg(e) AS bias
  FROM s GROUP BY ALL
)
SELECT config_id, count(*) AS origins, sum(n) AS targets, avg(mae) AS mae, sqrt(sum(sse) / sum(n)) AS rmse,
       sum(ae) / sum(aa) AS wape, avg(bias) AS bias
FROM d GROUP BY ALL ORDER BY config_id;
