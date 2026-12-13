#!/usr/bin/env python3
"""
Phase 3A/3B-Stage-1 baseline re-run: the EXISTING three detectors and three
forecasters, under the CORRECTED protocol (independent calibration,
horizon-separated forecasting with full coverage accounting, episode-based
alarm scoring with a consistent reset boundary and pre-existing-alarm
separation, true-vs-estimated dose), on the ORIGINAL (Phase 1) calibration
ranges. No new algorithm, no tuning, no Experiment 1-7 content beyond this
re-scoring. Fixed threshold 150 uSv/h unchanged from Phase 1.

A6 (mandatory final correction): this script now exports BOTH an aggregate
summary (results_corrected.json) AND a raw per-seed/per-worker/per-fault/
per-horizon record (raw_per_seed_metrics_corrected.json) from which every
aggregate number below can be independently recomputed, and from which
paired comparisons (same shift scored by all three detectors/forecasters)
remain possible. Point estimates and confidence intervals are both derived
from the SAME statistic (pooled MAE / pooled recall), differing only in
how uncertainty is quantified (seed-level bootstrap), to avoid the
Phase 1 "pooled point estimate paired with a per-seed-mean-based CI"
inconsistency.
"""
import json
import numpy as np
import simulate_corrected as sc


def _json_default(o):
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f'Object of type {o.__class__.__name__} is not JSON serializable')

fixed_threshold_usv_h = 150.0
N_BOOTSTRAP = 2000
rng_boot = np.random.default_rng(777)  # fixed seed for the bootstrap itself, documented here

detection_names = ('current_system', 'threshold_only', 'simple_zscore_ml')
periods = ('normal', 'fault')
forecast_models = ('current_linear', 'persistence', 'moving_avg')

raw_shift_records = []  # A6: one record per (seed, worker) -- the full raw export
# per-seed aggregates for bootstrap CIs (kept separate from raw_shift_records for speed)
detection_per_seed = {name: {s: [] for s in range(sc.N_SEEDS)} for name in detection_names}
forecast_sumabs_per_seed = {m: {h: {p: {s: [0.0, 0] for s in range(sc.N_SEEDS)} for p in periods} for h in (1, 2, 3)} for m in forecast_models}
coverage_totals = {h: {k: 0 for k in ('eligible', 'issued', 'abstained_missing_current',
                                      'abstained_insufficient_history', 'missing_target', 'scored')} for h in (1, 2, 3)}

for seed in range(sc.N_SEEDS):
    rng = np.random.default_rng(seed)
    assignments = ([sc.FAULT_TYPES[i % len(sc.FAULT_TYPES)] for i in range(sc.N_WORKERS_PER_SEED // 2)]
                   + [None] * (sc.N_WORKERS_PER_SEED - sc.N_WORKERS_PER_SEED // 2))
    rng.shuffle(assignments)

    for widx, fault_type in enumerate(assignments):
        worker = sc.simulate_one_worker_shift(rng, inject_fault_type=fault_type)
        rng_calib = np.random.default_rng(100000 + seed * 1000 + widx)  # independent, disjoint from evaluation rng

        det, true_dose, est_dose, unaccounted = sc.run_detection_trial_corrected(worker, fixed_threshold_usv_h, rng_calib)
        shift_detection = {}
        for name, r in det.items():
            s = sc.score_detector_corrected(r['flags'], worker['fault_active'], worker['fault_start'])
            shift_detection[name] = s
            detection_per_seed[name][seed].append(s)

        fc, coverage = sc.run_forecast_trial_corrected(worker)
        shift_forecast_summary = {}
        for m in forecast_models:
            shift_forecast_summary[m] = {}
            for h in (1, 2, 3):
                shift_forecast_summary[m][h] = {}
                for p in periods:
                    errs = fc[m][h][p]
                    s_abs = float(np.sum(np.abs(errs))) if errs else 0.0
                    n = len(errs)
                    shift_forecast_summary[m][h][p] = {'sum_abs_error': s_abs, 'n': n}
                    acc = forecast_sumabs_per_seed[m][h][p][seed]
                    acc[0] += s_abs
                    acc[1] += n
        for h in (1, 2, 3):
            for k in coverage_totals[h]:
                coverage_totals[h][k] += coverage[h][k]

        raw_shift_records.append({
            'seed': seed, 'worker': widx, 'fault_type': fault_type,
            'fault_category': worker['fault_category'],
            'detection': shift_detection,
            'dose': {
                'true_cumulative_dose_msv': true_dose,
                'estimated_cumulative_dose_msv': est_dose,
                'unaccounted_true_dose_msv': unaccounted,
            },
            'forecast_coverage': coverage,
            'forecast_summary': shift_forecast_summary,
        })

with open('raw_per_seed_metrics_corrected.json', 'w') as fh:
    json.dump(raw_shift_records, fh, indent=2, default=_json_default)

# ---- aggregate ----


def bootstrap_ci_pooled_recall(per_seed_bool_lists, n_boot=N_BOOTSTRAP):
    """Seed-level bootstrap around the SAME pooled statistic used as the
    point estimate (pooled recall = total detections / total faulty
    shifts), not a different per-seed-mean statistic."""
    seeds = [s for s in per_seed_bool_lists if per_seed_bool_lists[s]]
    if not seeds:
        return None, None
    boot_vals = []
    for _ in range(n_boot):
        sample = rng_boot.choice(seeds, size=len(seeds), replace=True)
        total_hits = sum(sum(per_seed_bool_lists[s]) for s in sample)
        total_n = sum(len(per_seed_bool_lists[s]) for s in sample)
        if total_n > 0:
            boot_vals.append(total_hits / total_n)
    if not boot_vals:
        return None, None
    return float(np.percentile(boot_vals, 2.5)), float(np.percentile(boot_vals, 97.5))


def bootstrap_ci_pooled_mae(per_seed_sumabs_n, n_boot=N_BOOTSTRAP):
    seeds = [s for s in per_seed_sumabs_n if per_seed_sumabs_n[s][1] > 0]
    if not seeds:
        return None, None
    boot_vals = []
    for _ in range(n_boot):
        sample = rng_boot.choice(seeds, size=len(seeds), replace=True)
        total_sum = sum(per_seed_sumabs_n[s][0] for s in sample)
        total_n = sum(per_seed_sumabs_n[s][1] for s in sample)
        if total_n > 0:
            boot_vals.append(total_sum / total_n)
    if not boot_vals:
        return None, None
    return float(np.percentile(boot_vals, 2.5)), float(np.percentile(boot_vals, 97.5))


summary = {'detection_overall': {}, 'detection_by_fault_type': {}, 'forecast': {}, 'dose_gap_summary': {},
           'forecast_coverage': {}, 'alarm_duration_distributions': {}}

for name in detection_names:
    all_scores = [s for seed_scores in detection_per_seed[name].values() for s in seed_scores]
    faulty = [s for s in all_scores if s['has_fault']]
    normal = [s for s in all_scores if not s['has_fault']]

    # A3 fix: event recall now uses NEW detections only, never pre-existing alarm coverage
    per_seed_new_detect = {s: [r['new_fault_detected'] for r in detection_per_seed[name][s] if r['has_fault']]
                            for s in range(sc.N_SEEDS)}
    total_new_hits = sum(d['new_fault_detected'] for d in faulty)
    pooled_recall = (total_new_hits / len(faulty)) if faulty else None
    recall_ci = bootstrap_ci_pooled_recall(per_seed_new_detect)

    pre_existing_rate = float(np.mean([d['pre_existing_alarm_active'] for d in faulty])) if faulty else None
    delays = [d['delay_min'] for d in faulty if d['new_fault_detected']]

    # A4: episodes/shift vs proportion of shifts WITH an alarm, episode-weighted duration, full distribution
    fa_minutes_normal = float(np.mean([d['false_alarm_minutes'] for d in normal])) if normal else None
    episodes_per_shift_normal = float(np.mean([d['n_false_episodes'] for d in normal])) if normal else None
    proportion_shifts_with_alarm = float(np.mean([d['any_false_episode'] for d in normal])) if normal else None
    all_false_durations_normal = [dur for d in normal for dur in d['false_episode_durations']]
    all_episode_durations_any_shift = [dur for d in all_scores for dur in d['all_episode_durations']]

    def pct(arr, q):
        return float(np.percentile(arr, q)) if arr else None

    summary['detection_overall'][name] = {
        'n_faulty_shifts': len(faulty), 'n_normal_shifts': len(normal),
        'event_recall_new_detection_only': pooled_recall,
        'event_recall_95ci_seed_bootstrap': recall_ci,
        'pre_existing_alarm_coverage_rate_among_faulty_shifts': pre_existing_rate,
        'mean_detection_delay_min_new_detections_only': float(np.mean(delays)) if delays else None,
        'false_alarm_minutes_per_shift_normal': fa_minutes_normal,
        'false_alarm_episodes_per_shift_normal': episodes_per_shift_normal,
        'proportion_of_normal_shifts_with_any_false_episode': proportion_shifts_with_alarm,
        'mean_false_episode_duration_min_episode_weighted': float(np.mean(all_false_durations_normal)) if all_false_durations_normal else None,
    }
    summary['alarm_duration_distributions'][name] = {
        'false_episodes_normal_shifts': {
            'n_episodes': len(all_false_durations_normal),
            'min': pct(all_false_durations_normal, 0), 'p25': pct(all_false_durations_normal, 25),
            'median': pct(all_false_durations_normal, 50), 'p75': pct(all_false_durations_normal, 75),
            'p90': pct(all_false_durations_normal, 90), 'max': pct(all_false_durations_normal, 100),
        },
        'all_episodes_any_shift': {
            'n_episodes': len(all_episode_durations_any_shift),
            'min': pct(all_episode_durations_any_shift, 0), 'p25': pct(all_episode_durations_any_shift, 25),
            'median': pct(all_episode_durations_any_shift, 50), 'p75': pct(all_episode_durations_any_shift, 75),
            'p90': pct(all_episode_durations_any_shift, 90), 'max': pct(all_episode_durations_any_shift, 100),
        },
    }

# detection_by_fault_type is computed directly from raw_shift_records,
# since detection_per_seed (used above for the overall/bootstrap stats)
# does not carry fault_type.
for f in sc.FAULT_TYPES:
    summary['detection_by_fault_type'][f] = {}
    for name in detection_names:
        rows = [r['detection'][name] for r in raw_shift_records if r['fault_type'] == f]
        recall = float(np.mean([r['new_fault_detected'] for r in rows])) if rows else None
        pre_existing = float(np.mean([r['pre_existing_alarm_active'] for r in rows])) if rows else None
        summary['detection_by_fault_type'][f][name] = {
            'n': len(rows), 'event_recall_new_detection_only': recall,
            'pre_existing_alarm_coverage_rate': pre_existing,
        }

for m in forecast_models:
    summary['forecast'][m] = {}
    for h in (1, 2, 3):
        combined_per_seed = {s: [forecast_sumabs_per_seed[m][h][p][s][0] for p in periods] for s in range(sc.N_SEEDS)}
        total_sum = sum(forecast_sumabs_per_seed[m][h][p][s][0] for p in periods for s in range(sc.N_SEEDS))
        total_n = sum(forecast_sumabs_per_seed[m][h][p][s][1] for p in periods for s in range(sc.N_SEEDS))
        pooled_mae = (total_sum / total_n) if total_n else None
        per_seed_overall = {s: [forecast_sumabs_per_seed[m][h]['normal'][s][0] + forecast_sumabs_per_seed[m][h]['fault'][s][0],
                                 forecast_sumabs_per_seed[m][h]['normal'][s][1] + forecast_sumabs_per_seed[m][h]['fault'][s][1]]
                            for s in range(sc.N_SEEDS)}
        mae_ci = bootstrap_ci_pooled_mae({s: tuple(v) for s, v in per_seed_overall.items()})

        by_period = {}
        for p in periods:
            p_sum = sum(forecast_sumabs_per_seed[m][h][p][s][0] for s in range(sc.N_SEEDS))
            p_n = sum(forecast_sumabs_per_seed[m][h][p][s][1] for s in range(sc.N_SEEDS))
            by_period[p] = {'n': p_n, 'mae': (p_sum / p_n) if p_n else None}

        summary['forecast'][m][f'horizon_{h}'] = {
            'n': total_n, 'mae_pooled': pooled_mae,
            'mae_95ci_seed_bootstrap': mae_ci,
            'mae_by_period': by_period,
        }

for h in (1, 2, 3):
    pers_mae = summary['forecast']['persistence'][f'horizon_{h}']['mae_pooled']
    for m in ('current_linear', 'moving_avg'):
        mae = summary['forecast'][m][f'horizon_{h}']['mae_pooled']
        summary['forecast'][m][f'horizon_{h}']['skill_vs_persistence'] = (1.0 - mae / pers_mae) if (mae is not None and pers_mae) else None

summary['forecast_coverage'] = coverage_totals
for h in (1, 2, 3):
    c = coverage_totals[h]
    summary['forecast_coverage'][h]['coverage_fraction_scored_over_eligible'] = (c['scored'] / c['eligible']) if c['eligible'] else None

dose_gap_by_category = {}
for cat in ('physical', 'measurement', 'attribution', None):
    rows = [r for r in raw_shift_records if r['fault_category'] == cat]
    if not rows:
        continue
    key = cat if cat else 'fault_free'
    gaps = [r['dose']['true_cumulative_dose_msv'] - r['dose']['estimated_cumulative_dose_msv'] for r in rows]
    unacc = [r['dose']['unaccounted_true_dose_msv'] for r in rows]
    dose_gap_by_category[key] = {
        'n': len(rows),
        'mean_true_minus_estimated_msv': float(np.mean(gaps)),
        'mean_unaccounted_true_dose_msv': float(np.mean(unacc)),
    }
summary['dose_gap_summary'] = dose_gap_by_category

with open('results_corrected.json', 'w') as fh:
    json.dump(summary, fh, indent=2, default=_json_default)
print(json.dumps(summary, indent=2, default=_json_default))
