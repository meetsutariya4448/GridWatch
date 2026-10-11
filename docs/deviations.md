# Deviations from the blueprint / frozen protocol

Each entry records what changed, why, when (relative to performance inspection) and its effect.
Entries are appended; none are deleted.

| ID | Date | Phase | Deviation | Reason | Performance seen before? | Effect |
|---|---|---|---|---|---|---|
| D1 | 2026-10-11 | M1 | Bulk reconciliation downloads full national six-month CSVs (~45 MB each, 11 files) transiently instead of a small bounded prefix; only ISNE rows are retained, national files deleted after hashing. | EIA server ignores HTTP byte ranges (returns 200 with the full file), so ISNE rows cannot be fetched in isolation. | No | Larger transient transfer (~0.5 GB); enables full-period, not just sampled, API-versus-bulk reconciliation and imputation-flag audit. |
| D2 | 2026-10-11 | M1 | `libomp` installed with Homebrew. | LightGBM 4.7.0 macOS wheel links `@rpath/libomp.dylib`; import failed without it. LightGBM and torch are run in separate processes to avoid two OpenMP runtimes in one process. | No | None on results. |
