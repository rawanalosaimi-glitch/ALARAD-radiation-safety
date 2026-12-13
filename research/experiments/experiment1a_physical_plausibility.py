#!/usr/bin/env python3
"""
Experiment 1A — Physical Plausibility Assessment (renamed from
"experiment1_recalibration.py" per the independent review: this experiment
uses the EXISTING, unmodified simulator parameters — it never recalibrates
anything, so "recalibration" was a mischaracterization of what it does.
E1B, in a separate script, is the actual evidence-informed recalibration
attempt.

Per the study protocol’s corrections to the numerical interpretation:
  - The annual-dose distribution is now built via bootstrap resampling of
    the empirical held-out shift-dose sample (shift_count draws per
    simulated "worker-year", repeated many times), not by multiplying a
    single shift's median by the shift count -- that earlier shortcut
    conflated "median shift dose x shift count" with "the median of the
    annual-dose distribution", which are not the same statistic.
  - Ratios to the Saudi benchmark and to the plausibility-band boundary
    are reported as exact computed values, not rounded descriptive ranges.
  - This experiment draws NO regulatory-compliance conclusion. It is a
    plausibility comparison between a SYNTHETIC Hp(10)-style quantity and
    a real annual EFFECTIVE DOSE benchmark; "the simulator's annual
    projection sits outside a stated plausibility band" is not the same
    claim as "a real worker or a real deployment would be out of
    regulatory compliance", and this script and its results document say
    so explicitly.
  - NRRC-R-01 Art. 22's limit is correctly stated as a 5-year ROLLING
    AVERAGE of 20 mSv/yr, with a separate single-year maximum of 50 mSv
    (subject to the regulation's own conditions) -- these are two
    distinct numbers, not interchangeable.

Held-out seeds 10-29 are reused here for direct comparability with the
original E1A result (these seeds were already examined in Stage 1 for
this exact experiment, so they are NOT treated as "unseen" -- this is a
historical-comparison re-run, not a confirmatory claim on fresh data).
Stage 2's NEW experiments (E2/E4/E5) use a fresh, previously unexamined
seed range instead; see STAGE2_FROZEN_PROTOCOLS.md.
"""
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import simulate_corrected as sc

DEV_SEEDS = list(range(10))
HELDOUT_SEEDS = list(range(10, 30))  # historical seeds, reused for comparability -- see docstring
SHIFT_COUNTS = [180, 200, 220]
GROUNDED_ROOMS = ['Cath Lab 1', 'Cath Lab 2', 'Cath Lab 3', 'Fluoroscopy Suite']  # list, not set: fixed iteration
UNGROUNDED_ROOMS = ['Nuclear Medicine', 'PET/CT Suite', 'CT Suite']              # order is required for exact,
                                                                                   # bit-reproducible bootstrap draws
                                                                                   # (a Python set's iteration order
                                                                                   # is hash-randomized per process
                                                                                   # and would silently break
                                                                                   # reproducibility -- found and
                                                                                   # fixed via the clean-room test)

SAUDI_IR_ANNUAL_MEAN_MSV = 1.53  # Aljuaid & Alsiraj 2026, effective dose (E), Interventional Radiology
ACCEPT_LOW, ACCEPT_HIGH = 0.3 * SAUDI_IR_ANNUAL_MEAN_MSV, 3.0 * SAUDI_IR_ANNUAL_MEAN_MSV
N_BOOTSTRAP_ANNUAL_DRAWS = 5000
BOOT_RNG = np.random.default_rng(555)  # fixed, documented bootstrap seed


def run_seed_set(seeds):
    per_room_shift_doses = {r: [] for r in sc.ROOMS}
    for seed in seeds:
        rng = np.random.default_rng(seed)
        for _ in range(sc.N_WORKERS_PER_SEED):
            worker = sc.simulate_one_worker_shift(rng, inject_fault_type=None)
            dose = float(np.sum(worker['true_rates']) * (1 / 60.0) / 1000.0)
            per_room_shift_doses[worker['room']].append(dose)
    return per_room_shift_doses


def bootstrap_annual_distribution(per_shift_doses, shift_count, n_draws=N_BOOTSTRAP_ANNUAL_DRAWS):
    """The ACTUAL empirical annual-dose distribution: resample shift_count
    shift-doses (with replacement) from the observed sample, sum them, and
    repeat n_draws times. The median/mean reported below are the real
    median/mean of this constructed distribution -- not a shift-level
    statistic multiplied by shift_count."""
    arr = np.array(per_shift_doses)
    if len(arr) == 0:
        return None
    draws = BOOT_RNG.choice(arr, size=(n_draws, shift_count), replace=True).sum(axis=1)
    return {
        'n_shifts_in_empirical_sample': len(arr),
        'annual_mean_msv': float(np.mean(draws)),
        'annual_median_msv': float(np.median(draws)),
        'annual_p05_msv': float(np.percentile(draws, 5)),
        'annual_p95_msv': float(np.percentile(draws, 95)),
    }


def main():
    dev = run_seed_set(DEV_SEEDS)
    heldout = run_seed_set(HELDOUT_SEEDS)

    out = {'protocol': 'Phase3B_Experiment1A_Frozen_Protocol (see STAGE2_FROZEN_PROTOCOLS.md)',
           'seed_set_note': 'Historical seeds 0-29, reused for direct comparability with the Stage 1 E1A result; '
                             'not presented as unseen/confirmatory data.',
           'dev_seeds_sanity_check': {}, 'raw_per_shift_doses_heldout': {}, 'heldout_annual_distributions': {},
           'acceptance_check': {}}

    for room in sc.ROOMS:
        out['dev_seeds_sanity_check'][room] = {'n_shifts': len(dev[room]),
                                                'mean_shift_dose_msv': float(np.mean(dev[room])) if dev[room] else None}
        out['raw_per_shift_doses_heldout'][room] = heldout[room]  # A6/Stage2: full raw per-shift values, not just aggregates

    for room in sc.ROOMS:
        out['heldout_annual_distributions'][room] = {}
        for sc_count in SHIFT_COUNTS:
            out['heldout_annual_distributions'][room][f'shift_count_{sc_count}'] = bootstrap_annual_distribution(heldout[room], sc_count)

    grounded_shift_doses = []
    for room in GROUNDED_ROOMS:
        grounded_shift_doses.extend(heldout[room])
    pooled_200 = bootstrap_annual_distribution(grounded_shift_doses, 200)
    pooled_180 = bootstrap_annual_distribution(grounded_shift_doses, 180)
    pooled_220 = bootstrap_annual_distribution(grounded_shift_doses, 220)

    annual_median = pooled_200['annual_median_msv']
    in_band = ACCEPT_LOW <= annual_median <= ACCEPT_HIGH
    out['acceptance_check'] = {
        'rooms_checked': sorted(GROUNDED_ROOMS),
        'rooms_not_checked_insufficient_evidence': sorted(UNGROUNDED_ROOMS),
        'saudi_benchmark_msv_per_year_effective_dose': SAUDI_IR_ANNUAL_MEAN_MSV,
        'plausibility_band_msv_per_year': [ACCEPT_LOW, ACCEPT_HIGH],
        'pooled_grounded_rooms_annual_median_msv_bootstrap_200_shifts': annual_median,
        'exact_ratio_to_saudi_benchmark': annual_median / SAUDI_IR_ANNUAL_MEAN_MSV,
        'exact_ratio_to_band_upper_bound': annual_median / ACCEPT_HIGH,
        'sensitivity_180_shifts_annual_median_msv': pooled_180['annual_median_msv'],
        'sensitivity_220_shifts_annual_median_msv': pooled_220['annual_median_msv'],
        'within_plausibility_band': bool(in_band),
        'note_on_measurement_quantity': 'Cross-quantity comparison: simulator output is Hp(10)-style (personal dose '
                                         'equivalent); Saudi benchmark is effective dose (E). Plausibility comparison '
                                         'only -- see Experiment 1 protocol doc.',
        'note_on_regulatory_interpretation': 'This is a plausibility finding about a SYNTHETIC quantity versus a real '
                                              'benchmark. It does NOT constitute, and must never be read as, a claim '
                                              'that any real worker or deployment is in or out of regulatory '
                                              'compliance. NRRC-R-01 Art. 22 sets a 20 mSv/yr limit as a 5-YEAR '
                                              'ROLLING AVERAGE, with a separate 50 mSv single-year maximum under the '
                                              'regulation\'s own conditions -- these are two distinct figures, '
                                              'neither of which this synthetic projection can be validly compared '
                                              'against as a compliance test.',
    }
    with open(os.path.join(os.path.dirname(__file__), '..', 'results', 'raw', 'experiment1a_results.json'), 'w') as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps({k: v for k, v in out.items() if k != 'raw_per_shift_doses_heldout'}, indent=2))


if __name__ == '__main__':
    main()
