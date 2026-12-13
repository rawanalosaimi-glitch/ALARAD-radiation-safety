# ALARAD Research Evaluation

Independent, reproducible, synthetic-data research evaluation of ALARAD's detection, forecasting, cumulative-dose, and knowledge-retrieval logic, prepared for scientific peer review (ICAIRE).

**ALARAD is a research-stage prototype evaluated entirely on synthetic data.** No part of this directory constitutes clinical validation, operational readiness, or regulatory compliance. Regulatory *relevance* is established throughout; regulatory *compliance* is never claimed.

## Project overview and objectives

This evaluation answers three questions: (1) what governance controls, mapped to verified NRRC/IAEA/ICRP/NDMO/UNESCO instruments, would a trustworthy version of ALARAD need; (2) does its predictive layer detect or forecast abnormal occupational radiation exposure better than simple statistical baselines; (3) how should such a system be assured before any operational or clinical claim is made. See `docs/ALARAD_Final_Revised_Manuscript.pdf` for the full manuscript.

## System architecture

ALARAD's live pipeline (dose/risk side): synthetic per-room baseline rate → per-worker reading (room baseline × procedure multiplier, distance²/shielding corrections) → `computeAnomaly()` (deviation classification + cumulative-dose thresholding) → `linearForecast()` (6-point OLS, 3-step projection) → dashboard alert. This research directory evaluates that pipeline via an independent Python simulator and a JS-to-Python equivalence test suite; it never substitutes for, or claims to be, the live application.

## Repository structure (this directory)

```
research/
  README.md                    this file
  src/                          corrected Python simulator, baseline re-run script, JS-equivalence harness
  parameters/                   ALARAD_Research_Parameters.xlsx / .json — every experimental parameter, sourced
  results/
    raw/                        per-experiment JSON (aggregate + per-seed/per-shift where applicable)
    summary/                    ALARAD_Final_Experimental_Results.csv — flat, machine-readable key results
    figures/                    the manuscript's 8 figures (PNG + PDF)
    tables/                     (reserved — manuscript tables are embedded directly in the manuscript/supplement)
  experiments/                  experiment1a .. experiment7, plus two post-hoc reanalysis scripts
  tests/                        23 unit tests + 3 JS-Python equivalence tests
  evaluated_js_source/          read-only snapshot of the live application's evaluated JS files
  knowledge_base/                provenance note for the historical reference CSV (the CSV itself is not duplicated here — see note below)
  regulatory/                   ALARAD_Final_Regulatory_Traceability_Matrix.xlsx, Regulatory_Traceability.csv
  docs/                         manuscript (docx+pdf), supplementary materials (docx+pdf), frozen protocols, methods/reproduction notes
  requirements.txt
  checksums.txt                 SHA-256 of every file in this directory
```

**Note on the knowledge-base CSV:** the 2,818-row `ALARAD_Knowledge_Base.csv` at the repository root is the historical reference corpus; `knowledge_base/REFERENCE_CORPUS_PROVENANCE.txt` records its checksum. It was **not** independently re-evaluated in the E6 experiment reported here (which evaluates the 7 entries hard-coded in `mockRepository.js` only) and is not duplicated into this directory to avoid unnecessary redistribution.

## Installation and dependencies

- Python 3.11+ (tested on 3.11.18 and 3.13.5), `numpy==2.4.6` (see `requirements.txt`; numpy 2.3.5 also verified).
- Node.js v18+ (tested on v22.16.0 and v22.23.5) — required only for the JavaScript-Python equivalence tests.
- No other dependencies.

```bash
pip install -r research/requirements.txt
```

## Reproduction — exact commands

All commands below assume the working directory is `research/`.

```bash
# Unit tests (23 tests)
PYTHONPATH=src python3 -m unittest discover -s tests -p "test_*.py" -v

# JS-Python equivalence tests only (3 tests; requires node)
PYTHONPATH=src python3 -m unittest tests.test_js_equivalence -v

# Each experiment (writes to results/raw/)
cd experiments
python3 experiment1a_physical_plausibility.py
python3 experiment1b_evidence_informed_recalibration.py
python3 experiment2_geometry_detection.py
python3 experiment3_cumulative_dose.py
python3 experiment4_sensor_fault_detection.py
python3 experiment5_forecasting.py
python3 experiment6_kb_validation.py
python3 experiment7_robustness.py

# Post-hoc statistical reanalyses (E2 seed-block CI reconstruction; E5 Bonferroni multiplicity correction; E5 forecast-coverage reconciliation)
python3 final_statistical_reanalysis.py
python3 forecast_coverage_reanalysis.py

# Phase 3A/B corrected baseline re-run (run FROM src/, writes to its own directory)
cd ../src
python3 run_corrected_baseline.py
```

Every script is deterministic given its documented, frozen seeds; re-running reproduces its output exactly (confirmed: experiment1a/experiment2 regenerate byte-identical JSON from this exact layout; full details in `docs/Reproduction_Record.txt`).

## Where to find things

- **Experimental parameters**: `parameters/ALARAD_Research_Parameters.xlsx` (and `.json`) — every parameter used, its value, unit, source type (literature-derived / regulatory / implementation-defined / research assumption), the experiment(s) it applies to, and its exact source.
- **Results**: `results/raw/` (one JSON per experiment, plus two original-precorrection files for E2/E4/E6 — see "Historical vs. corrected" below — plus the two post-hoc reanalysis JSONs); `results/summary/ALARAD_Final_Experimental_Results.csv` (flat key-results table).
- **Figures and tables**: `results/figures/` (Figures 1–8, referenced in the manuscript); manuscript tables are embedded in `docs/ALARAD_Final_Revised_Manuscript.pdf` and the supplement.
- **Regulatory documentation**: `regulatory/ALARAD_Final_Regulatory_Traceability_Matrix.xlsx` and `Regulatory_Traceability.csv`.
- **Data and code availability**: this directory, at the commit/tag recorded in the manuscript's Data and Code Availability section (see below).

## Historical vs. corrected results — explicitly distinguished

- `experiment2_results_ORIGINAL_PRECORRECTION.json`, `experiment4_results_ORIGINAL_PRECORRECTION.json`, `experiment6_results_ORIGINAL_PRECORRECTION.json`: preserved, not deleted. A confirmed denominator defect in the original E4 evaluation code diluted two detectors' true recall from 100% to an apparent 33.3%; this was found and fixed during this project's own methodological audit. The corrected files (`experiment4_results.json`, etc.) are the ones cited in the manuscript. See `docs/Phase3B_Stage1_Correction_Report.md` (where present) and `docs/Research_Methods_and_Results.txt` for the full audit trail.
- Seeds 0–29 are historical (examined in an earlier evaluation round) and are reused only for E1A/E1B/E3's direct comparability to that round — never presented as unseen confirmatory data for this round's own design decisions (E2, E4, E5 use a disjoint, previously-unexamined seed range; see `parameters/`).

## Negative findings and limitations — not hidden

This research reports several negative and mixed findings prominently, by design: the shipped 3-step forecaster has negative skill versus naive persistence at 2- and 3-minute horizons; the live application's cumulative-dose double-correction moves estimates away from true exposure in 100% of 280 tested shifts; the sensor drift-fault detector achieves 0% recall at every tested threshold; the simulator's physical calibration remains substantially implausible (7.5–21× a confirmed Saudi benchmark) even after a partial, evidence-informed correction; knowledge-base retrieval accuracy did not improve with a more complete knowledge base. Full limitations: `docs/ALARAD_Final_Supplementary_Materials.pdf` and the manuscript's Limitations section.

## Citation

If referencing this work, cite the manuscript in `docs/ALARAD_Final_Revised_Manuscript.pdf`: "Governing Predictive Radiation Safety for Hospital Staff: A Framework and Simulation Study of ALARAD in Saudi Arabia" (Alosaimi, Alkhathlan, Almarghalani).

## Licensing and source-code access

Licensing terms for this research code have not yet been separately confirmed by the author team at the time of this commit. The evaluated application code remains under this repository's existing terms (see repository root).

## Scope and standing limitations

Synthetic data only; no real dosimeter hardware; no clinical pilot; no model trained on real dose data. No independent radiologist, Radiation Safety Officer, or regulatory lawyer has reviewed the knowledge-base question set or governance-control mapping. See the manuscript's Limitations section (13 items) and `docs/Research_Methods_and_Results.txt` (S1–S12) for the complete, itemized list.
