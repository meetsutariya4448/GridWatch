# MLflow run and evidence index

Backend: SQLite `tracking/mlflow.db` (metadata) + local artifact root `artifacts/mlruns/` (both git-ignored; regenerated
by the rebuild). Experiment `gridwatch/ERCO/h24/delay24/protocol-v1`. UI (optional, localhost only):
`.venv/bin/mlflow ui --backend-store-uri sqlite:///tracking/mlflow.db --host 127.0.0.1 --port 5000`.

Runs recorded: 67 (status counts: {'FINISHED': 66, 'FAILED': 1}). The FAILED run is the first validation
parent, which stopped at dataset logging before any model was fit; it is retained as a failure record.

Every child run records: region, snapshot and registry SHA-256, protocol SHA-256, uv.lock SHA-256, git commit, assumed
delay, context, bridge, prediction and scored steps, seed, threads, device, configuration, fit cutoffs, refit count,
metrics, failure counts, runtime and peak RSS; artifacts: forecast Parquet (hash tagged), fit log, config, daily scores and
the last-refit model (LightGBM/ridge flavors; harmonic-AR parameters as JSON). Test-stage champion runs also store all
nine monthly boosters. Chronos-2 runs log revision, weight SHA-256, runtime JSON and provenance files; weights are not uploaded.

## Recovery gate (M6)

| Check | Result |
|---|---|
| lightgbm-0ef50615: forecast artifact recovered by run id, sha256 matches tag | passed |
| lightgbm-0ef50615: recovered ledger equals local ledger | passed |
| lightgbm-0ef50615: reloaded model reproduces stored predictions | passed |
| lightgbm-0ef50615: DuckDB recomputed MAE equals logged MLflow metric | passed |
| ridge-a6e54d00: forecast artifact recovered by run id, sha256 matches tag | passed |
| ridge-a6e54d00: recovered ledger equals local ledger | passed |
| ridge-a6e54d00: reloaded model reproduces stored predictions | passed |
| ridge-a6e54d00: DuckDB recomputed MAE equals logged MLflow metric | passed |
| all ledgers share identical scored (origin, target) keys | passed |

## Key runs

| Stage | Run name | Run ID |
|---|---|---|
| validation2024 | validation2024-parent-0e3cb3c3 | `ddafcaec62884a6fba8eb872fefec70c` |
| validation2024 | validation2024-parent-0e3cb3c3 | `9f2f0a9ef7f04995abae2242fe8ce223` |
| pretest | pretest-parent-0e3cb3c3 | `e2c0ff56b10347e68d01b561de074bcc` |
| pretest | pretest-last_value-44136fa3-0e3cb3c3 | `7d944412878e4458ac624cadb8f97015` |
| pretest | pretest-daily_seasonal-44136fa3-0e3cb3c3 | `1a5e1a7736f3454bb9c8010884bef7eb` |
| pretest | pretest-weekly_seasonal-44136fa3-0e3cb3c3 | `53677a3d9e1741e3bc9876462b7473de` |
| pretest | pretest-ridge-9dbff847-0e3cb3c3 | `b139af02820843b782e32ca87ff0dc45` |
| pretest | pretest-harmonic_ar1-f73d495f-0e3cb3c3 | `494756ad7bf64ac291de122646caada1` |
| pretest | pretest-lightgbm-acc49569-0e3cb3c3 | `aaef8772b4954b18a8083dbccfca60d3` |
| pilot2025 | pilot2025-chronos2-e19c427c-0e3cb3c3 | `198d20888f354085b49c493776547531` |
| pretest | pretest-lightgbm_demand_only-19cf4710-0e3cb3c3 | `df6d13745cf944b2b3b30c5d4388aa59` |
| pretest | pretest-lightgbm_q0.05-f20bbd3c-0e3cb3c3 | `3e4389c39b6f449fa644c8d7e2607997` |
| pretest | pretest-lightgbm_q0.10-e98249ea-0e3cb3c3 | `86e78e248a5f4546806760efbf38c61b` |
| pretest | pretest-lightgbm_q0.50-dee055cf-0e3cb3c3 | `22b9a5742bfc4b60857f2bd4a8bbb08f` |
| pretest | pretest-lightgbm_q0.90-7b7d5134-0e3cb3c3 | `b0404c565e25416c811d4ac5a5d39297` |
| pretest | pretest-lightgbm_q0.95-01a177cd-0e3cb3c3 | `58ad720fbbfe49b8919540b975dff789` |
| pretest | pretest-chronos2-e19c427c-0e3cb3c3 | `18224bbf263446578e9b945eb0fceb22` |
| calibration2025 | calibration2025-intervals-0e3cb3c3 | `30781d106aa3418085b53035a722c730` |
| test | test-chronos2-e19c427c-0e3cb3c3 | `b226722c59c047ff94c99d485da31469` |
| test | test-parent-0e3cb3c3 | `fa5e6d5ba2a74680836d6048df61ceaf` |
| test | test-last_value-44136fa3-0e3cb3c3 | `b4aeb36697d4437fbb284223833863e6` |
| test | test-daily_seasonal-44136fa3-0e3cb3c3 | `5af6c665424646b6acbfcd1f791fc201` |
| test | test-weekly_seasonal-44136fa3-0e3cb3c3 | `f0390af79c324571a6ce315b9eefa086` |
| test | test-ridge-9dbff847-0e3cb3c3 | `c95cb5ab1a8d42dbaf96504deb047cfd` |
| test | test-harmonic_ar1-f73d495f-0e3cb3c3 | `8f27d102911840588494b7c238cc3c33` |
| test | test-lightgbm-acc49569-0e3cb3c3 | `8faa3c89f2594797b380026fbde86875` |
| test | test-lightgbm_demand_only-19cf4710-0e3cb3c3 | `fca56b99f96a4ecb954f3e4aae2e1d00` |
| test | test-lightgbm_q0.05-f20bbd3c-0e3cb3c3 | `073b67122bd242f7bcf7cc15a6489fd9` |
| test | test-lightgbm_q0.10-e98249ea-0e3cb3c3 | `59fc1a5a4bbe4c3790b1a87d8a4dc5a7` |
| test | test-lightgbm_q0.50-dee055cf-0e3cb3c3 | `0448a81b56c04110aa36739ac8a225e3` |
| test | test-lightgbm_q0.90-7b7d5134-0e3cb3c3 | `0b44d22bf13f48798f7b12449753efbf` |
| test | test-lightgbm_q0.95-01a177cd-0e3cb3c3 | `60dba0b335444d1c8b689cc328d4bc06` |
| test2026 | test2026-intervals-0e3cb3c3 | `c6b96d4c8b914a4f85b294f426002a8a` |
| test2026 | test2026-evaluation-0e3cb3c3 | `496b31d8affc4d6caaffd3662837f6d2` |
| sensitivity_delay48 | sensitivity_delay48-parent-0e3cb3c3 | `9fa221538def408d904639947bf44be9` |
| sensitivity_delay48 | sensitivity_delay48-weekly_seasonal-44136fa3-0e3cb3c3 | `ef6bea3b9f814f22bb950080ff1258b8` |
| sensitivity_delay48 | sensitivity_delay48-daily_seasonal-44136fa3-0e3cb3c3 | `4053f81ee3d546368a7b966e55d0cbdf` |
| sensitivity_delay48 | sensitivity_delay48-lightgbm-acc49569-0e3cb3c3 | `d47c2066a7ce413ea3ad79d255799ad1` |
| sensitivity_delay48 | sensitivity_delay48-chronos2-e19c427c-0e3cb3c3 | `82388565f98f4127aa004da5b5ce9904` |
