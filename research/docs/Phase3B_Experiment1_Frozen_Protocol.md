# Experiment 1 — Simulator Recalibration: Frozen Protocol

**Frozen before any confirmatory run.** Any change after this point requires a new, dated version of this file with the reason stated.

## 1. Purpose and explicit limits of this experiment

This experiment checks whether the simulator's existing per-room/per-worker parameter ranges produce annual cumulative doses that fall in a **physically plausible range**, benchmarked against real literature and the newly-confirmed Saudi study. **It is a plausibility/validation check, not proof that the recalibrated physics is correct, and it is explicitly NOT a fitting procedure: no parameter range is adjusted to force agreement with the Saudi annual means.** where department-specific literature evidence is insufficient to ground a parameter, that department's result is reported as **limited/inconclusive**, not forced to look successful.

## 2. Measurement quantity — documented, not assumed

The simulator's `rate` (µSv/h) is a synthetic per-minute "dosimeter reading" at the worker's body position, already attenuated by the worker's own configured `dist`/`shield` values at the point of generation (see `simulate_corrected.py: simulate_one_worker_shift`). **This most closely resembles a personal dose equivalent, Hp(10)-style quantity** (a dosimeter worn on the body, read at a point, attenuated by personal shielding) — it is explicitly **not**:
- **Effective dose (E):** E requires tissue-weighting factors across organs; this simulator has no organ/tissue model at all, only a single whole-body-proxy number.
- **Ambient dose equivalent, H*(10):** H\*(10) is an area/environmental quantity independent of any individual's personal shielding; this simulator's value is inherently personal (depends on the specific worker's `dist`/`shield`).

**This is a documentation choice made explicitly for this experiment, not a fact established by the original code** (which never names an ICRU quantity). The confirmed PubMed source (Aljuaid & Alsiraj, 2026) reports "annual average effective dose" — a **different quantity (E)** from what this simulator produces (Hp(10)-style). Comparing the simulator's annual sum against the paper's effective-dose figures is therefore a **cross-quantity plausibility comparison, not a like-for-like validation** — this is stated explicitly here and must be stated in any manuscript text, not to equate dose quantities without justification. The justification for using it anyway, as a *plausibility* check only: for low-dose occupational exposure to photons without strong internal contamination, Hp(10) and E are commonly treated in practice as order-of-magnitude comparable (within roughly a factor of ~1-2, per ICRU/ICRP dosimetry convention for whole-body photon exposure) — sufficient for a *plausibility* band, not for a *validation* claim.

## 3. Department-specific parameters, sources, and where evidence is insufficient

| Room | Distance source | Shielding source | Evidence status |
|---|---|---|---|
| Cath Lab 1/2/3 | Cardiovascular Journal of Africa, vol. 32 no. 5 (2021): measured cardiologist/nurse standing distance ≈0.6 m during cath-lab procedures (paper itself notes imprecision from operator movement) | HPS apron-transmission guidance + PMC3965340 (measured 0.5mm-Pb apron transmission, ≈0.02%-6.6% by kVp) | **Partially grounded** — distance and shielding each have one cited source, but neither is cath-lab-specific on both axes simultaneously, and no cited source gives a joint distance×shielding×kVp distribution for this room type specifically |
| Fluoroscopy Suite | Same CVJA distance source (closest available proxy; fluoroscopy and cath-lab share an interventional radiology geometry) | Same HPS/PMC3965340 apron sources | **Partially grounded**, same caveats as above, plus the distance source is a proxy from a different (though related) clinical setting |
| Nuclear Medicine | **No cited source identified** | **No cited source identified** | **Insufficient evidence — reported as inconclusive, not recalibrated** |
| PET/CT Suite | **No cited source identified** | **No cited source identified** | **Insufficient evidence — reported as inconclusive, not recalibrated** |
| CT Suite | **No cited source identified** | **No cited source identified** | **Insufficient evidence — reported as inconclusive, not recalibrated** |

**Consequence, decided and frozen now:** Experiment 1 recalibrates/validates **only** Cath Lab 1/2/3 and Fluoroscopy Suite (the interventional-radiology-type rooms), where literature sources — however imperfect — exist. Nuclear Medicine, PET/CT Suite, and CT Suite are explicitly **not** recalibrated in this round; their existing parameter ranges remain unvalidated, and this is reported as a named limitation, not silently passed over.

## 4. Department-specific workload/exposure-duration assumption (frozen)

No cited source for shift-count-per-year or annual workload distribution was identified for any department (per the Required Scientific References gap list). **Assumption, stated explicitly, with a sensitivity range, not a point value:** 180-220 worked shifts/year per worker (center value 200), each shift the existing 480-minute (8-hour) simulated shift. This is a **documented assumption**, not a literature-derived figure — reported as such, and swept across the stated range for a sensitivity band rather than a single annual number.

## 5. Parameters frozen for this run

- Existing parameter ranges (unchanged, NOT tuned): `proc_mult ~ Uniform(0.8, 1.4)`, `dist ~ Uniform(0.8, 2.5)` m, `shield ~ Uniform(0.3, 0.7)` (transmission fraction).
- Annual dose = per-shift true cumulative dose (from `simulate_corrected.py`'s `true_cumulative_dose`, i.e. the physically-grounded quantity, not a detector's estimate) × shift count, shift count swept over {180, 200, 220}.
- **Calibration parameter uncertainty is propagated, not collapsed to a point estimate:** `dist` and `shield` are left as their full existing distributions (not fixed at a single literature-cited value) specifically so that parameter uncertainty flows through to the annual-dose distribution, per the explicit "account for uncertainty in calibration parameters" instruction.

## 6. Dev / held-out split

- **Development seeds 0-9:** used only to confirm the simulation runs and produces a sane output shape. No parameter, range, or acceptance criterion may be adjusted based on seeds 0-9's numeric results.
- **Held-out seeds 10-29 (20 seeds):** the only seeds used for the confirmatory acceptance-criterion check reported below.

## 7. Acceptance criterion (frozen before the run)

For Cath Lab/Fluoroscopy workers only: the simulated annual dose distribution's median falls within **0.3-3× the confirmed Saudi Interventional Radiology annual mean (1.53 mSv)**, i.e. roughly 0.46-4.6 mSv — a wide, explicitly generous plausibility band (not a tight validation band) chosen because this is a cross-quantity (Hp(10) vs E) comparison with real workload-assumption uncertainty, and because the goal is to catch gross implausibility (e.g. two orders of magnitude off), not to claim precise physical validation. **This band was fixed before the run and is stated here, not chosen after seeing the result.** Nuclear Medicine/PET/CT/CT: no acceptance criterion is evaluated (insufficient evidence, per §3) — their simulated output is reported for completeness only, explicitly labeled as unvalidated.

## 8. Implementation fidelity vs. physical validity — kept as two separate conclusions

This experiment can only ever speak to **physical plausibility** (does the output fall in a reasonable real-world range). It says nothing about **implementation fidelity** (whether the Python port correctly reproduces `riskEngine.js`'s formulas) — that question is answered separately by the JS-Python equivalence tests (`test_js_equivalence.py`) and the SHA-256 source-snapshot verification, not by this experiment. The two conclusions are reported separately in the results document, never merged into one "validated" statement.
