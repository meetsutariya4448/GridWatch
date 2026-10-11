# Deviations from the blueprint / frozen protocol

Each entry records what changed, why, when (relative to performance inspection) and its effect.
Entries are appended; none are deleted.

| ID | Date | Phase | Deviation | Reason | Performance seen before? | Effect |
|---|---|---|---|---|---|---|
| D1 | 2026-10-11 | M1 | Bulk reconciliation downloads full national six-month CSVs (~45 MB each, 11 files) transiently instead of a small bounded prefix; only ISNE rows are retained, national files deleted after hashing. | EIA server ignores HTTP byte ranges (returns 200 with the full file), so ISNE rows cannot be fetched in isolation. | No | Larger transient transfer (~0.5 GB); enables full-period, not just sampled, API-versus-bulk reconciliation and imputation-flag audit. |
| D2 | 2026-10-11 | M1 | `libomp` installed with Homebrew. | LightGBM 4.7.0 macOS wheel links `@rpath/libomp.dylib`; import failed without it. LightGBM and torch are run in separate processes to avoid two OpenMP runtimes in one process. | No | None on results. |
| D3 | 2026-10-11 | M2 | Context-168 variant also drops `lag_168` and `chg_168` (protocol text listed only lag 336, biweekly and rolling 504). | A 168-slot context covers `c−167h … c`; `y[c−168h]` lies outside it. Clarification of the frozen intent, made before any model was fitted. | No | Context-168 ablation is internally consistent. |
| D4 | 2026-10-11 | M2 | Study region is **ERCO** (ERCOT), not the provisional ISNE. | Not a protocol change: the frozen outcome-blind gate failed ISNE (2024 eligible origins 94.0%) and NYIS (2024 88.0%, 2025 94.0%); ERCO is the first passing candidate in the fixed preference order. Local calendar becomes `America/Chicago`; holidays remain US federal (observed). | No forecasts computed for any region | All results describe ERCOT demand; ISNE/NYIS failures retained in the quality report. |
| D5 | 2026-10-11 | M3–M5 | Within-family "simpler configuration" order for the 1% tie rule made explicit: ridge — larger α simpler; harmonic-AR — smaller K_daily+K_weekly, then smaller K_daily; LightGBM — fewer leaves, then larger min_data_in_leaf, then larger learning rate (fewer trees). Ordinal calendar integers are used as numeric tree features. | Protocol said "ties within 1% → simpler" without an order. Fixed before any validation score was computed. | No | Deterministic selection. |
