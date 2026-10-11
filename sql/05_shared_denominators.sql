-- 05 Shared origin/target denominators across model ledgers (anti-joins).
-- Input: ledgers(model, config_id, origin_utc, step, target_end_utc) for scored steps 25-48.
-- Every model must have exactly the same (origin, target_end) keys; any row returned is a mismatch.
WITH keys AS (SELECT DISTINCT config_id, origin_utc, target_end_utc FROM ledgers WHERE step BETWEEN 25 AND 48),
ref AS (SELECT origin_utc, target_end_utc FROM keys WHERE config_id = (SELECT min(config_id) FROM keys)),
cfg AS (SELECT DISTINCT config_id FROM keys)
SELECT c.config_id, 'missing' AS kind, count(*) AS n
FROM cfg c CROSS JOIN ref r
ANTI JOIN keys k ON k.config_id = c.config_id AND k.origin_utc = r.origin_utc AND k.target_end_utc = r.target_end_utc
GROUP BY ALL
UNION ALL
SELECT k.config_id, 'extra', count(*) FROM keys k ANTI JOIN ref r USING (origin_utc, target_end_utc) GROUP BY ALL;
