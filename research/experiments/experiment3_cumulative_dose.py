#!/usr/bin/env python3
"""
Experiment 3 — Cumulative Dose Calculation (final interpretation round).

Preserves the original 280-held-out-shift comparison (seeds 10-29, same
as Stage 1 -- a historical re-run, not a confirmatory claim on fresh
data). Adds, per the independent review:

  - Full-shift true dose (integral of true_rates over ALL 480 minutes,
    regardless of sensor validity) reported SEPARATELY from:
  - True dose during valid sensor observations only (the subset of true
    dose that occurred during minutes the sensor actually reported).
  - Estimated dose during valid observations (single- and double-
    correction, both restricted to the same valid-minute mask).
  - Unobserved dose during missing-data intervals (true dose that
    occurred while the sensor was NaN -- this is dose no estimate could
    possibly have captured, and is reported as its own number, not
    folded into a bias/error figure that would make it look like a
    detector failure).
  - Paired per-shift error differences (double_error - single_error,
    paired at the shift level since both methods are computed from the
    SAME minute-mask and SAME true dose) with a SEED-CLUSTERED bootstrap
    CI (resampling whole seeds, not individual shifts, to respect that
    shifts within a seed are not independent of the seed's own draw).

This experiment explicitly does NOT generalize its 100% finding beyond
the tested synthetic parameter ranges (dist ~ U(0.8,2.5), shield ~
U(0.3,0.7), the existing fault mechanisms) -- see the results document.
It does not modify the live ALARAD application.
"""
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import simulate_corrected as sc

HELDOUT_SEEDS = list(range(10, 30))
N_BOOTSTRAP = 2000
BOOT_RNG = np.random.default_rng(778)  # distinct, fixed, documented


def double_correction_rate(sensor_rate, dist, shield):
    return (sensor_rate / max(0.2, dist * dist)) * shield


def compare_one_shift(worker, seed, widx):
    sensor = worker['sensor_rates']
    true_rates = worker['true_rates']
    dist, shield = worker['dist'], worker['shield']
    n = len(sensor)

    full_shift_true_dose = float(np.sum(true_rates) * (1 / 60.0) / 1000.0)
    true_dose_valid_only = 0.0
    unobserved_true_dose = 0.0
    single_dose = 0.0
    double_dose = 0.0

    for t in range(n):
        if np.isnan(sensor[t]):
            unobserved_true_dose += (true_rates[t] * (1 / 60.0)) / 1000.0
            continue
        true_dose_valid_only += (true_rates[t] * (1 / 60.0)) / 1000.0
        single_dose += (sensor[t] * (1 / 60.0)) / 1000.0
        double_dose += (double_correction_rate(sensor[t], dist, shield) * (1 / 60.0)) / 1000.0

    return {
        'seed': seed, 'worker': widx,
        'fault_type': worker['fault_type'], 'fault_category': worker['fault_category'],
        'full_shift_true_dose_msv': full_shift_true_dose,
        'true_dose_during_valid_observations_msv': true_dose_valid_only,
        'unobserved_true_dose_during_missing_data_msv': unobserved_true_dose,
        'single_correction_estimate_msv': single_dose,
        'double_correction_estimate_msv': double_dose,
        'single_error_msv': single_dose - true_dose_valid_only,
        'double_error_msv': double_dose - true_dose_valid_only,
    }


def run_seed_set(seeds):
    records = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        assignments = ([sc.FAULT_TYPES[i % len(sc.FAULT_TYPES)] for i in range(sc.N_WORKERS_PER_SEED // 2)]
                       + [None] * (sc.N_WORKERS_PER_SEED - sc.N_WORKERS_PER_SEED // 2))
        rng.shuffle(assignments)
        for widx, fault_type in enumerate(assignments):
            worker = sc.simulate_one_worker_shift(rng, inject_fault_type=fault_type)
            records.append(compare_one_shift(worker, seed, widx))
    return records


def seed_clustered_bootstrap_ci(records, value_fn, n_boot=N_BOOTSTRAP):
    """Resample whole SEEDS with replacement (not individual shifts), since
    shifts drawn within one seed's rng stream are not independent of each
    other at the seed level -- a shift-level bootstrap would understate
    uncertainty."""
    by_seed = {}
    for r in records:
        by_seed.setdefault(r['seed'], []).append(r)
    seeds = list(by_seed.keys())
    boot_means = []
    for _ in range(n_boot):
        sample_seeds = BOOT_RNG.choice(seeds, size=len(seeds), replace=True)
        vals = [value_fn(r) for s in sample_seeds for r in by_seed[s]]
        if vals:
            boot_means.append(float(np.mean(vals)))
    return float(np.percentile(boot_means, 2.5)), float(np.percentile(boot_means, 97.5))


def summarize(rows):
    if not rows:
        return None
    full_true = np.array([r['full_shift_true_dose_msv'] for r in rows])
    valid_true = np.array([r['true_dose_during_valid_observations_msv'] for r in rows])
    unobserved = np.array([r['unobserved_true_dose_during_missing_data_msv'] for r in rows])
    single_err = np.array([r['single_error_msv'] for r in rows])
    double_err = np.array([r['double_error_msv'] for r in rows])
    paired_diff = double_err.__abs__() - single_err.__abs__()  # >0 means double-correction is WORSE (further from truth)
    closer_double = np.abs(double_err) < np.abs(single_err)

    single_ci = seed_clustered_bootstrap_ci(rows, lambda r: r['single_error_msv'])
    double_ci = seed_clustered_bootstrap_ci(rows, lambda r: r['double_error_msv'])
    paired_diff_ci = seed_clustered_bootstrap_ci(rows, lambda r: abs(r['double_error_msv']) - abs(r['single_error_msv']))

    return {
        'n': len(rows),
        'mean_full_shift_true_dose_msv': float(np.mean(full_true)),
        'mean_true_dose_during_valid_observations_msv': float(np.mean(valid_true)),
        'mean_unobserved_true_dose_during_missing_data_msv': float(np.mean(unobserved)),
        'single_correction_mean_bias_msv': float(np.mean(single_err)),
        'single_correction_mean_bias_95ci_seed_clustered': single_ci,
        'double_correction_mean_bias_msv': float(np.mean(double_err)),
        'double_correction_mean_bias_95ci_seed_clustered': double_ci,
        'mean_paired_abs_error_difference_double_minus_single_msv': float(np.mean(paired_diff)),
        'paired_abs_error_difference_95ci_seed_clustered': paired_diff_ci,
        'fraction_shifts_double_correction_closer_to_truth': float(np.mean(closer_double)),
    }


def main():
    heldout_records = run_seed_set(HELDOUT_SEEDS)

    cats = ['physical', 'measurement', 'attribution', None]
    by_category = {}
    for cat in cats:
        rows = [r for r in heldout_records if r['fault_category'] == cat]
        if rows:
            by_category[cat if cat else 'fault_free'] = summarize(rows)

    out = {
        'protocol': 'Experiment 3 final interpretation round -- see Phase3B_Experiment3_Frozen_Protocol.md',
        'seed_set_note': 'Historical seeds 10-29, reused for direct comparability with Stage 1; not presented as unseen data.',
        'scope_caveat': 'This result characterizes the double-correction formula\'s behavior ONLY within the tested '
                         'synthetic parameter ranges (dist ~ U(0.8,2.5) m, shield ~ U(0.3,0.7), the existing fault '
                         'mechanisms). It is not generalized to other parameter ranges, real dosimeter hardware, or '
                         'any deployment context not tested here.',
        'interpretation_statement': 'Double correction is inappropriate under the assumed input semantics of this '
                                     'simulator: sensor_rates is documented (Experiment 1/3 frozen protocols) as '
                                     'already representing a personal dose-rate reading taken AT the worker\'s '
                                     'location, i.e. already reflecting that worker\'s actual distance and shielding '
                                     'at the point of measurement. Applying a second inverse-square/shielding '
                                     'correction to such a reading has no physical basis under this semantics -- it '
                                     'is not a question of which correction happens to be numerically closer, but '
                                     'of the double-correction formula assuming an input (an un-attenuated, '
                                     'source-side reading) that this simulator\'s sensor_rates is not.',
        'raw_per_shift_records': heldout_records,
        'results_by_category': by_category,
    }
    with open(os.path.join(os.path.dirname(__file__), '..', 'results', 'raw', 'experiment3_results.json'), 'w') as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps({k: v for k, v in out.items() if k != 'raw_per_shift_records'}, indent=2))


if __name__ == '__main__':
    main()
