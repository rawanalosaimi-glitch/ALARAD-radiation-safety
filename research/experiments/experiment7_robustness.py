#!/usr/bin/env python3
"""
Experiment 7 — Robustness and Sensitivity Analysis.

Full 2^4 = 16-corner factorial across four factors (distance, shielding,
procedure-mix, missing-data rate), using the ALREADY-FROZEN seed list from
Phase2_Frozen_Experimental_Protocol.md (seeds 2000-2159: 16 corners x 10
seeds/corner, fixed enumeration order distance{lo,hi} x shielding{lo,hi}
x procedure-mix{lo,hi} x missing-data{lo,hi}, standard binary order). This
pre-existing freeze is honored exactly as written -- it is NOT
renumbered or reassigned for Stage 2.

Corners vary the SAMPLING RANGES fed into the same simulate_one_worker_shift
physics (not the physics formula itself). "Missing-data rate" (a factor
not in the original simulate_one_worker_shift signature) is implemented
as an independent post-hoc NaN-injection probability applied to the
already-generated sensor_rates series, leaving true_rates untouched --
consistent with the measurement-fault semantics used throughout Phase 3A/B
(a missing reading is a measurement gap, never evidence of zero exposure).

Outcome metric: simple_zscore_ml detector's event recall (new-detection-
only) and current_linear's horizon-1 forecast MAE, evaluated identically
across all 16 corners using the already-corrected (Phase 3A/B) scoring
functions. ALL main effects and ALL first-order interactions are reported
from the factorial decomposition -- not only ones exceeding an arbitrary
threshold.
"""
import itertools
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import simulate_corrected as sc

FACTORS = ['distance', 'shielding', 'procedure_mix', 'missing_data']
LEVELS = {
    'distance': {'lo': (0.8, 1.4), 'hi': (1.6, 2.5)},
    'shielding': {'lo': (0.3, 0.45), 'hi': (0.55, 0.7)},
    'procedure_mix': {'lo': (0.8, 1.0), 'hi': (1.2, 1.4)},
    'missing_data': {'lo': 0.0, 'hi': 0.05},  # extra post-hoc NaN-injection probability per minute
}
CORNER_ORDER = list(itertools.product(['lo', 'hi'], repeat=4))  # standard binary order, 16 corners
FIXED_THRESHOLD_USV_H = 150.0


def simulate_corner_shift(rng, corner, inject_fault_type):
    dist_range = LEVELS['distance'][corner[0]]
    shield_range = LEVELS['shielding'][corner[1]]
    proc_range = LEVELS['procedure_mix'][corner[2]]
    extra_missing_p = LEVELS['missing_data'][corner[3]]

    room = rng.choice(sc.ROOMS)
    baseline_rate = sc.BASELINE_RATES_USV_H[room]
    proc_mult = rng.uniform(*proc_range)
    dist = rng.uniform(*dist_range)
    shield = rng.uniform(*shield_range)
    effective_baseline = baseline_rate * proc_mult

    true_rates = np.zeros(sc.SHIFT_MINUTES)
    sensor_rates = np.zeros(sc.SHIFT_MINUTES)
    fault_active = np.zeros(sc.SHIFT_MINUTES, dtype=bool)
    fault_start = None
    fault_end = None
    if inject_fault_type is not None:
        fault_start = int(rng.integers(100, sc.SHIFT_MINUTES - 120))
        fault_duration = int(rng.integers(20, 90))
        fault_end = min(sc.SHIFT_MINUTES, fault_start + fault_duration)
        fault_active[fault_start:fault_end] = True

    frozen_value = None
    for t in range(sc.SHIFT_MINUTES):
        noise = rng.normal(1.0, 0.08)
        base = max(0.0, (effective_baseline / max(0.2, dist ** 2)) * shield * noise)
        true_rates[t] = base
        reading = base
        if fault_active[t]:
            f = inject_fault_type
            frac = (t - fault_start) / max(1, (fault_end - fault_start))
            if f == 'shielding_failure':
                reading = base / max(shield, 0.15) * 0.95
                true_rates[t] = reading
            elif f == 'leakage_spike':
                reading = base * rng.uniform(2.5, 4.0)
                true_rates[t] = reading
            elif f == 'sensor_drift':
                reading = base * (1.0 + 0.6 * frac)
            elif f == 'frozen_sensor':
                if frozen_value is None:
                    frozen_value = reading
                reading = frozen_value
            elif f == 'lost_connection':
                reading = np.nan
            elif f == 'handover_error':
                reading = base * rng.uniform(0.05, 0.3)
        if extra_missing_p > 0 and not np.isnan(reading) and rng.uniform() < extra_missing_p:
            reading = np.nan  # EXTRA missing-data factor, independent of the fault mechanism itself
        sensor_rates[t] = reading

    return {'room': room, 'baseline': effective_baseline, 'true_rates': true_rates, 'sensor_rates': sensor_rates,
            'fault_active': fault_active, 'fault_type': inject_fault_type, 'fault_start': fault_start,
            'dist': dist, 'shield': shield}


def run_corner(corner, seeds):
    recalls = []
    forecast_errs = []
    for seed in seeds:
        rng = np.random.default_rng(seed)
        assignments = (['shielding_failure'] * 1 + [None] * (sc.N_WORKERS_PER_SEED - 1))
        rng.shuffle(assignments)
        for fault_type in assignments:
            worker = simulate_corner_shift(rng, corner, fault_type)
            rng_calib = np.random.default_rng(900000 + seed)
            calib = sc.generate_independent_calibration_series(rng_calib, worker['room'],
                                                                 worker['baseline'] / sc.BASELINE_RATES_USV_H[worker['room']],
                                                                 worker['dist'], worker['shield'])
            mu, sigma = np.mean(calib), np.std(calib) + 1e-9
            flags = np.zeros(sc.SHIFT_MINUTES, dtype=bool)
            for t in range(sc.SHIFT_MINUTES):
                r = worker['sensor_rates'][t]
                if np.isnan(r):
                    continue
                flags[t] = abs((r - mu) / sigma) > 3.0
            s = sc.score_detector_corrected(flags, worker['fault_active'], worker['fault_start'])
            if s['has_fault']:
                recalls.append(s['new_fault_detected'])

            errs, coverage = sc.run_forecast_trial_corrected(worker)
            forecast_errs.extend(errs['current_linear'][1]['normal'] + errs['current_linear'][1]['fault'])

    return {
        'zscore_recall': float(np.mean(recalls)) if recalls else None,
        'forecast_mae_h1': float(np.mean(forecast_errs)) if forecast_errs else None,
    }


def main():
    corner_results = {}
    seed_offset = 2000
    for corner in CORNER_ORDER:
        seeds = list(range(seed_offset, seed_offset + 10))
        corner_results[corner] = run_corner(corner, seeds)
        seed_offset += 10
    assert seed_offset == 2160, f'seed range must end at 2160 per the frozen Phase2 protocol, got {seed_offset}'

    def grand_mean(metric):
        vals = [v[metric] for v in corner_results.values() if v[metric] is not None]
        return float(np.mean(vals)) if vals else None

    def main_effect(factor_idx, metric):
        gm = grand_mean(metric)
        lo_vals = [v[metric] for c, v in corner_results.items() if c[factor_idx] == 'lo' and v[metric] is not None]
        hi_vals = [v[metric] for c, v in corner_results.items() if c[factor_idx] == 'hi' and v[metric] is not None]
        return (float(np.mean(hi_vals)) - float(np.mean(lo_vals))) if (lo_vals and hi_vals) else None

    def interaction_effect(i, j, metric):
        # standard 2-factor interaction via the four sub-cell means, averaged over the other two factors
        cells = {}
        for level_i, level_j in itertools.product(['lo', 'hi'], repeat=2):
            vals = [v[metric] for c, v in corner_results.items() if c[i] == level_i and c[j] == level_j and v[metric] is not None]
            cells[(level_i, level_j)] = float(np.mean(vals)) if vals else None
        if any(v is None for v in cells.values()):
            return None
        return 0.5 * ((cells[('hi', 'hi')] - cells[('lo', 'hi')]) - (cells[('hi', 'lo')] - cells[('lo', 'lo')]))

    main_effects = {metric: {FACTORS[i]: main_effect(i, metric) for i in range(4)} for metric in ('zscore_recall', 'forecast_mae_h1')}
    interactions = {metric: {f'{FACTORS[i]}_x_{FACTORS[j]}': interaction_effect(i, j, metric)
                              for i, j in itertools.combinations(range(4), 2)}
                     for metric in ('zscore_recall', 'forecast_mae_h1')}

    out = {
        'protocol': 'Experiment 7 -- 16-corner 2^4 factorial, seeds 2000-2159 per Phase2_Frozen_Experimental_Protocol.md (already frozen, honored unchanged)',
        'corner_results': {str(c): v for c, v in corner_results.items()},
        'grand_means': {metric: grand_mean(metric) for metric in ('zscore_recall', 'forecast_mae_h1')},
        'main_effects': main_effects,
        'first_order_interactions': interactions,
        'note': 'ALL main effects and ALL first-order interactions are reported, not only those exceeding a threshold.',
    }
    with open(os.path.join(os.path.dirname(__file__), '..', 'results', 'raw', 'experiment7_results.json'), 'w') as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps({k: v for k, v in out.items() if k != 'corner_results'}, indent=2))


if __name__ == '__main__':
    main()
