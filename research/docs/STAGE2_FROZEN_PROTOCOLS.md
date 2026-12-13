# Phase 3B Stage 2 — Frozen Protocols (Experiments 2, 4, 5, 6, 7)

All decisions below were fixed **before** any confirmatory run. Any change after this point requires a new, dated version of this file with the reason stated.

## Seed discipline (applies across E2, E4, E5)

- **Historical seeds (0-29):** already examined repeatedly across Phase 1/3A/Stage 1. Reused only for direct, historical comparability (e.g., re-running E1A/E3), **never presented as unseen confirmatory data for a Stage-2 design decision.**
- **Stage 2 dev/tuning seeds (5000-5009, 10 seeds):** a fresh range, never examined before this round. Used ONLY to tune E4's detection-window thresholds and E5's EMA smoothing parameter. No acceptance judgment is drawn from these seeds.
- **Stage 2 confirmatory seeds (6000-6029, 30 seeds):** a fresh range, never examined before this round, used for the actual reported E2/E4/E5 results. Once E4/E5's thresholds are frozen from the dev seeds, they are applied unchanged here.
- **E7's seed list (2000-2159, 16 corners × 10 seeds/corner)** was already frozen in `Phase2_Frozen_Experimental_Protocol.md`, before this Stage 2 round began, and is honored here exactly as originally written — not renumbered or reassigned.
- **E6 (Knowledge Base)** is a deterministic, non-stochastic evaluation (keyword-matching against a frozen question set) — no seed range applies.

## Experiment 2 — Geometry-Aware Anomaly Detection

- **Operationally available geometry inputs (frozen definition):** a worker's CONFIGURED distance/shielding setting — a static, per-shift setup value an administrator would enter (e.g. "this worker's typical position and apron rating for this room"), **not** a live physics read. This is the same category of input the EXISTING `current_system` detector already uses for its room/procedure baseline. No detector in this experiment reads `fault_active` or `true_rates` (simulator-only ground truth) — verified by the same static-audit discipline used throughout Phase 3A/B.
- **Correction:** deviation computed against a personalized expected rate (`effective_baseline / dist² × shield`) instead of the raw room/procedure baseline alone.
- **Non-inferiority margin (already frozen, `Phase2_Frozen_Experimental_Protocol.md`):** recall must not drop by more than 5 percentage points absolute vs. `current_system`.
- Both detectors run on identical simulated shifts; results reported overall and split by physical vs. non-physical fault category.

## Experiment 4 — Sensor Fault Detection

- **Candidate detector-threshold set (already frozen, `Phase2_Frozen_Experimental_Protocol.md`):** {2, 3, 5, 10}, applied to both the frozen-reading detector's window length and the drift detector's window length.
- **Selection rule (frozen before any dev run):** choose the threshold maximizing (recall on the target fault type) − (false-positive rate on fault-free shifts + a dedicated legitimate-stable-reading scenario), computed on dev seeds only.
- **Quantization:** all readings rounded to 0.5 µSv/h before any detector sees them, to test realistic sensor resolution.
- **Legitimate stable-reading scenario:** a dedicated, low-variance, fault-free synthetic shift, added specifically to probe false positives.
- No target recall/false-alarm rate is asserted as self-evidently correct — no external operational-tolerance source was identified this round, so results are reported descriptively.

## Experiment 5 — Forecasting Evaluation

- **Models compared:** `current_linear`, `persistence`, `moving_avg` (all unchanged from Phase 3A/B's corrected scoring), plus a new `ema` (exponential moving average) forecaster.
- **EMA's smoothing parameter (model-selection decision):** swept over {0.1, 0.2, 0.3, 0.5} on dev seeds only, selected by lowest horizon-1 MAE, then frozen and applied unchanged to the confirmatory seeds. **The selected alpha is never re-chosen after seeing the confirmatory result** — the dev/confirmatory split exists specifically to prevent model selection and confirmation from using the same data.
- Horizons 1/2/3 scored separately, reusing the existing no-oracle, abstention-aware scoring discipline.
- Paired confidence intervals (seed-clustered bootstrap, 2000 resamples) reported for each candidate model's MAE difference vs. persistence, at each horizon.

## Experiment 6 — Knowledge Base Validation

- **Question set:** the already-frozen 30-question set (10 original + 20 new) from `Phase2_Frozen_Experimental_Protocol.md`, reproduced verbatim in `experiment6_kb_validation.py` — not altered.
- **Two separate evaluations, never blended:** (1) retrieval accuracy (does the algorithm surface the expected entry), scored against both the original 6-entry KB (Phase 1's incomplete examination) and the corrected 7-entry KB; (2) regulatory factual accuracy, checked **only** for KB entries whose cited source document this study has independently read in full (confirmed: entry 1 citing R-01/SR02; entry 6 citing SR03) — all other entries explicitly labeled "not independently verified," never assumed correct by omission.
- **Disclosure:** no radiologist, Radiation Safety Officer, or regulatory lawyer has reviewed any KB answer — stated explicitly in the results, not left implicit.

## Experiment 7 — Robustness and Sensitivity Analysis

- **Factorial design (already frozen):** full 2⁴ = 16-corner design across distance, shielding, procedure-mix, and missing-data-rate, each corner assigned the next 10 consecutive seeds from the already-frozen 2000-2159 range, in the fixed enumeration order stated in `Phase2_Frozen_Experimental_Protocol.md`.
- **Missing-data-rate factor:** implemented as an independent, post-hoc NaN-injection probability applied to the already-generated `sensor_rates` (0% at the "lo" level, 5% at "hi"), leaving `true_rates` untouched — consistent with the measurement-fault semantics used throughout.
- **Outcome metrics:** `simple_zscore_ml` event recall (new-detection-only) and `current_linear` horizon-1 forecast MAE.
- **Reporting:** every main effect and every first-order interaction from the factorial decomposition is reported, with no threshold-based suppression.
