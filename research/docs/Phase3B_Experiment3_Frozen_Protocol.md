# Experiment 3 — Cumulative Dose Calculation: Frozen Protocol

**Frozen before any confirmatory run.** Any change after this point requires a new, dated version of this file with the reason stated.

## 1. Purpose

Determine, empirically rather than by assumption, whether `riskEngine.js`'s `computeAnomaly()` double-correction (applying a second inverse-square/shielding correction, `effectiveRate = rate/dist² × shield`, to a `rate` value that is itself already geometry-attenuated at the point of generation) makes the live application's cumulative-dose estimate **closer to or further from** true physical exposure, compared to using the raw `rate` with no further correction ("single-correction," i.e. no re-correction at all). **The original assumption that double-correction necessarily lowers the estimate is explicitly not carried into this experiment — the direction and magnitude of the effect are measured, not presumed.**

## 2. Measurement quantities (see Experiment 1 §2 for full discussion — restated here for this experiment's specific comparison)

- **True physical dose:** integral of `true_rates` (the simulator's physically-grounded, uncorrupted exposure series) — the quantity this experiment treats as ground truth. Documented as a personal-dose-equivalent-style (Hp(10)-like) quantity, per Experiment 1 §2.
- **Single-correction estimate:** integral of `sensor_rates` as reported, with no further geometry correction applied (this is what a system that simply logs the operator-entered reading would compute).
- **Double-correction estimate:** integral of `(sensor_rates / dist²) × shield`, using the SAME `dist`/`shield` values already baked into the worker's own geometry at generation time — an exact reproduction of `computeAnomaly()`'s own `effectiveRate` formula, applied to the (already geometry-reflecting) `sensor_rates`.

Both estimates are computed only over minutes with a valid (non-NaN) sensor reading, exactly as `run_detection_trial_corrected` already does for the single-correction case; the double-correction estimate uses the identical minute-by-minute validity mask, so the two are directly comparable (same observed minutes, same true-dose denominator).

## 3. What is NOT changed or assumed

- No fault-detection logic, no forecasting logic, and no alarm-episode logic from Phase 3A is touched.
- The underlying physics generating `true_rates`/`sensor_rates` (`simulate_one_worker_shift`) is unchanged — this experiment only adds two different POST-HOC dose-estimation formulas applied to the already-generated `sensor_rates`, and compares both against the already-tracked `true_rates` integral.
- Neither estimate has a free/tunable parameter — both are pinned to the exact formulas already present in the codebase (Python `estimated_cumulative_dose` = single-correction; `effectiveRate` formula = double-correction, verbatim from `riskEngine.js`). There is nothing to overfit; the dev/held-out split exists to keep this experiment methodologically consistent with the rest of Phase 3B Stage 1, not because tuning risk exists here.

## 4. Dev / held-out split

- **Development seeds 0-9:** used only to confirm the comparison code runs correctly end-to-end (e.g., that both estimates and the true-dose integral are computed over the same minute mask). No acceptance judgment is drawn from these seeds.
- **Held-out seeds 10-29 (20 seeds, same seeds as Experiment 1):** the only seeds used for the confirmatory comparison reported in the results document.

## 5. Metrics (frozen)

Per shift: `single_error = single_correction_estimate - true_dose`; `double_error = double_correction_estimate - true_dose` (signed, so direction/bias is visible, not just magnitude). Aggregated per fault category (physical / measurement / attribution / fault-free, same taxonomy as Phase 3A) and overall: mean signed error (bias), mean absolute error, and the **fraction of shifts where |double_error| < |single_error|** (i.e., how often double-correction is actually closer to truth) — reported as a finding, not assumed in either direction.

## 6. Acceptance / reporting criterion (frozen before the run)

There is no pass/fail acceptance threshold for this experiment — it is a direct empirical comparison, and **both directions of result are reportable findings**: if double-correction is found to move the estimate further from true dose in the majority of shifts, that is reported plainly as evidence the live application's dose-cumulation logic should not apply a second geometry correction; if it moves the estimate closer, that is reported with equal plainness. **Implementation fidelity (does the Python double-correction formula exactly match `riskEngine.js`'s `effectiveRate` formula) is verified separately, via direct line-by-line code comparison stated in the results document, and is never substituted for the physical-validity question (which estimate is closer to true dose) — these are reported as two separate conclusions, per the explicit instruction.**
