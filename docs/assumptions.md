# Assumptions and their status

Final statuses are maintained in [sources_licenses_assumptions.md](sources_licenses_assumptions.md); the table below is the
M0 snapshot written before data acquisition.

Status values: **assumed** (study rule, not verifiable here), **to verify** (gate pending),
**verified** (executed evidence linked), **failed**, **unresolved**.

| ID | Assumption | Status | Evidence / resolution |
|---|---|---|---|
| A1 | Demand becomes available 24 h after its hour end | assumed | Study rule; no EIA release SLA is claimed. 48 h delay sensitivity planned. |
| A2 | API `period` is the UTC hour-ending timestamp | to verify | Reconcile against bulk `UTC Time at End of Hour` for ISNE (M2). |
| A3 | API `megawatthours` per hourly row equals bulk `Demand (MW)` hourly-integrated value | to verify | Value comparison against bulk files (M2). |
| A4 | The snapshot is revised, not first-publication vintages | assumed (known limitation) | EIA-930 corrections; vintages unavailable. Disclosed in every report. |
| A5 | ISNE passes the outcome-blind quality gate | to verify | Full pretest audit (M2). |
| A6 | US federal holidays (observed) approximate New England holiday effects | assumed | Regional holiday effects are hypotheses. |
| A7 | Chronos-2 pinned revision weights predate 2026 targets | to verify | Publisher history says first added 2025-10-30; local SHA-256 at M7. |
| A8 | Chronos-2 pretraining excluded ISNE/EIA data | unresolved (cannot verify) | Region/domain overlap unknown; no held-out-from-vendor claim. |
| A9 | Calendar features are deterministic and origin-known | assumed | Holidays library rule set recorded with version. |
| A10 | Exchangeability for conformal-style guarantees | not assumed | Dependent, drifting series; empirical coverage only. |
