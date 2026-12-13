#!/usr/bin/env python3
"""
Experiment 5 — Forecasting Evaluation: current_linear, persistence,
moving_avg (all three unchanged from Phase 3A/B's corrected scoring
infrastructure) PLUS a new EMA (exponential moving average) forecaster.

Horizons 1/2/3 scored separately, reusing the exact same no-oracle,
abstention/coverage-aware scoring discipline as
simulate_corrected.run_forecast_trial_corrected (reimplemented here only
to add the EMA column, since that function's signature is otherwise
frozen and unmodified).

EMA's smoothing parameter alpha is a MODEL-SELECTION decision: it is
swept over a pre-specified candidate set on DEV SEEDS ONLY (5000-5009),
selected once (lowest horizon-1 MAE), FROZEN, and then evaluated,
unchanged, on CONFIRMATORY seeds (6000-6029). The selected alpha is never
re-chosen or adjusted after seeing the confirmatory result -- this is the
exact split the study protocol’s "do not select a preferred model
using held-out data and then report that same data as independent
confirmation" instruction requires.

Paired confidence intervals (seed-clustered bootstrap, same convention as
Experiment 3) are reported for each candidate-vs-persistence MAE
difference, at each horizon.
"""
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import simulate_corrected as sc

DEV_SEEDS = list(range(5000, 5010))
CONFIRMATORY_SEEDS = list(range(6000, 6030))
CANDIDATE_ALPHAS = [0.1, 0.2, 0.3, 0.5]
N_BOOTSTRAP = 2000
BOOT_RNG = np.random.default_rng(779)


def run_forecast_trial_with_ema(worker, alpha):
    """Same abstention/coverage discipline as simulate_corrected.
    run_forecast_trial_corrected, extended with an EMA forecaster. EMA
    state resets on the same gap-triggers as the raw-history buffer (no
    carried-forward stale values, no oracle access to fault_active)."""
    sensor = worker['sensor_rates']
    n = len(sensor)
    errors = {m: {h: [] for h in (1, 2, 3)} for m in ('current_linear', 'persistence', 'moving_avg', 'ema')}

    raw_history = []
    ema_val = None
    for t in range(n):
        rate = sensor[t]
        if not np.isnan(rate):
            raw_history.append(rate)
            ema_val = rate if ema_val is None else (alpha * rate + (1 - alpha) * ema_val)
        else:
            raw_history = []
            ema_val = None
            continue

        if len(raw_history) < sc.MIN_HISTORY_FOR_FORECAST:
            continue

        trailing6 = raw_history[-sc.MIN_HISTORY_FOR_FORECAST:]
        _, forecast3 = sc.linear_forecast(trailing6)
        last_val = trailing6[-1]
        mavg = np.mean(trailing6)

        for h in (1, 2, 3):
            target_idx = t + h
            if target_idx >= n:
                continue
            actual = sensor[target_idx]
            if np.isnan(actual):
                continue
            errors['current_linear'][h].append(abs(forecast3[h - 1] - actual))
            errors['persistence'][h].append(abs(last_val - actual))
            errors['moving_avg'][h].append(abs(mavg - actual))
            errors['ema'][h].append(abs(ema_val - actual))  # EMA forecast = current smoothed level, held flat across horizons

    return errors


def run_seed_set(seeds, alpha):
    per_seed = {m: {h: {} for h in (1, 2, 3)} for m in ('current_linear', 'persistence', 'moving_avg', 'ema')}
    for seed in seeds:
        rng = np.random.default_rng(seed)
        assignments = ([sc.FAULT_TYPES[i % len(sc.FAULT_TYPES)] for i in range(sc.N_WORKERS_PER_SEED // 2)]
                       + [None] * (sc.N_WORKERS_PER_SEED - sc.N_WORKERS_PER_SEED // 2))
        rng.shuffle(assignments)
        for widx, fault_type in enumerate(assignments):
            worker = sc.simulate_one_worker_shift(rng, inject_fault_type=fault_type)
            errors = run_forecast_trial_with_ema(worker, alpha)
            for m in errors:
                for h in (1, 2, 3):
                    per_seed[m][h].setdefault(seed, []).extend(errors[m][h])
    return per_seed


def tune_ema_alpha_on_dev():
    best_alpha, best_mae = None, None
    stats = {}
    for alpha in CANDIDATE_ALPHAS:
        per_seed = run_seed_set(DEV_SEEDS, alpha)
        all_errs = [e for seed_errs in per_seed['ema'][1].values() for e in seed_errs]
        mae = float(np.mean(all_errs)) if all_errs else None
        stats[alpha] = mae
        if mae is not None and (best_mae is None or mae < best_mae):
            best_alpha, best_mae = alpha, mae
    return best_alpha, stats


def seed_clustered_bootstrap_ci_diff(per_seed_a, per_seed_b, n_boot=N_BOOTSTRAP):
    """Paired difference (MAE_a - MAE_b) via seed-clustered bootstrap.
    Uses precomputed per-seed (sum, count) aggregates -- not raw list
    concatenation per resample -- so cost is O(n_boot x n_seeds), not
    O(n_boot x total_n)."""
    seeds = list(per_seed_a.keys())
    sum_a = {s: float(np.sum(per_seed_a[s])) for s in seeds}
    cnt_a = {s: len(per_seed_a[s]) for s in seeds}
    sum_b = {s: float(np.sum(per_seed_b[s])) for s in seeds}
    cnt_b = {s: len(per_seed_b[s]) for s in seeds}
    boot = []
    for _ in range(n_boot):
        sample = BOOT_RNG.choice(seeds, size=len(seeds), replace=True)
        ta, ca = sum(sum_a[s] for s in sample), sum(cnt_a[s] for s in sample)
        tb, cb = sum(sum_b[s] for s in sample), sum(cnt_b[s] for s in sample)
        if ca and cb:
            boot.append((ta / ca) - (tb / cb))
    return float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))


def main():
    best_alpha, dev_alpha_stats = tune_ema_alpha_on_dev()

    confirmatory_per_seed = run_seed_set(CONFIRMATORY_SEEDS, best_alpha)

    out = {
        'protocol': 'Experiment 5 -- EMA alpha tuned on dev seeds 5000-5009, frozen, evaluated on confirmatory seeds 6000-6029',
        'ema_alpha_tuning': {'candidates': CANDIDATE_ALPHAS, 'dev_horizon1_mae_by_alpha': dev_alpha_stats, 'selected_alpha': best_alpha},
        'horizons': {},
    }
    for h in (1, 2, 3):
        horizon_out = {}
        pers_errs = confirmatory_per_seed['persistence'][h]
        pers_all = [e for s in pers_errs.values() for e in s]
        pers_mae = float(np.mean(pers_all)) if pers_all else None
        for m in ('current_linear', 'persistence', 'moving_avg', 'ema'):
            m_errs = confirmatory_per_seed[m][h]
            all_errs = [e for s in m_errs.values() for e in s]
            mae = float(np.mean(all_errs)) if all_errs else None
            rmse = float(np.sqrt(np.mean(np.array(all_errs) ** 2))) if all_errs else None
            skill = (1.0 - mae / pers_mae) if (mae is not None and pers_mae) else None
            diff_ci = seed_clustered_bootstrap_ci_diff(m_errs, pers_errs) if m != 'persistence' else None
            horizon_out[m] = {'n': len(all_errs), 'mae': mae, 'rmse': rmse, 'skill_vs_persistence': skill,
                               'paired_mae_diff_vs_persistence_95ci_seed_clustered': diff_ci}
        out['horizons'][f'horizon_{h}'] = horizon_out

    with open(os.path.join(os.path.dirname(__file__), '..', 'results', 'raw', 'experiment5_results.json'), 'w') as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
