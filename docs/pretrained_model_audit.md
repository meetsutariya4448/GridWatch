# Pretrained model licensing, provenance and contamination audit (M7)

| Item | Evidence |
|---|---|
| Model | `amazon/chronos-2`, ~119.5 M float32 parameters (config `Chronos2Model`, T5-style, 12 layers) |
| Pinned revision | `e19c427c73837c00b5e932da5fbfede2929677ce` — Hub resolved exactly this SHA; last modified 2025-11-05 |
| Weights | `model.safetensors`, 477,930,472 bytes; **local SHA-256 `ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42` equals the publisher value** (`evidence/m7/chronos2_weight_verification.json`) |
| License | Model card metadata `license: apache-2.0` (card copy: `evidence/m7/chronos2_model_card_README.md`). Weights are **not** redistributed in this repository or release package; they are downloaded by pinned revision and verified by checksum. |
| Code | `chronos-forecasting` 2.3.2 (Apache-2.0), `torch` 2.14.1, CPU float32, 4 threads, `cross_learning=False`, batch size 1 |
| Native output | 21 quantile levels 0.01–0.99 (config.json); the study uses native 0.05/0.10/0.50/0.90/0.95, so native 80% and 90% intervals exist and no tail is interpolated. Point forecast = native median. |

## Timing and contamination disclosures

1. **Exact weights predate the 2026 test targets.** Publisher history adds the same weight bytes on
   2025-10-30; the pinned revision is dated 2025-11-05. Test targets run 2026-01-01 01:00 … 2026-10-01 00:00 UTC.
2. **Region/domain overlap is plausible and unresolved.** The model card lists a subset of
   `autogluon/chronos_datasets` and `Salesforce/GiftEvalPretrain` plus synthetic data. The Chronos
   Datasets repository contains an `ercot` dataset: 8 ERCOT weather-zone hourly load series from
   2004-01-01 01:00 to 2021-09-01 00:00 (`evidence/m7/chronos_datasets_ercot_coverage.json`). Whether that
   dataset was in the Chronos-2 training subset is not stated in the card; it does not overlap our
   December 2021 – October 2026 dates, but the model may have learned ERCOT load patterns.
3. **Earlier development inference is a retrospective simulation.** Forecasts for December 2024 – 2025
   origins used a checkpoint released in late 2025; the model did not exist at those historical origins
   and its pretraining corpus may include data up to its release.
4. **Held out from my training ≠ held out from vendor pretraining.** The 2026 test period is held out
   from every model fit and selection in this study; no claim is made that it is certified unseen by the
   vendor beyond the release-date argument above.

## Resource gates (pilot, 8 pretest 2025 origins; `evidence/m7/runtime_pilot2025.json`)

Load 3.03 s (local cache), first call 0.075 s, warm 0.045 s/origin (max 0.046 s), peak process RSS
1.02 GB (+0.87 GB over the pre-load process), cache 478 MB. Projected calibration-plus-test inference for
669 origins: ≈ 33 s, far within the 12-hour envelope; the Bolt-small fallback was not needed.
Download of the pinned snapshot: 13.7 s (network-dependent; not a benchmark).
