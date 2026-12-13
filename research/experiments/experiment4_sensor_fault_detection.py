#!/usr/bin/env python3
"""
Experiment 4 — Sensor Fault Detection (frozen readings, sensor drift,
intermittent dropout, lost connection), with legitimate stable readings
and measurement quantization as explicit test conditions, and threshold
tuning strictly separated from confirmatory evaluation.

POST-HOC DENOMINATOR CORRECTION (final audit round): the original version
of this script computed each detector's recall over every shift with
`has_fault=True` (i.e. ANY of the three injected fault types), rather
than filtering to the shifts actually carrying that detector's OWN
target fault. Since `frozen_sensor`, `sensor_drift`, and `lost_connection`
are each assigned to exactly one worker per confirmatory seed (30 shifts
each, 90 total "any-fault" shifts out of 420), this incorrectly pooled
all three fault types into every detector's recall denominator — diluting
e.g. the dropout detector's TRUE recall on `lost_connection` (which it
detects deterministically and completely) with 60 `frozen_sensor`/
`sensor_drift` shifts it cannot detect by construction (no NaN is
produced), and likewise for the other two detectors. This explains the
originally reported "33.3%" recall figure for ALL THREE target-specific
detectors: each is (roughly) 30 correct detections / 90 pooled-fault
shifts, not 30/30 as intended. FIXED by tagging each per-shift record
with its actual `injected_fault_type` and filtering `summarize()`'s
recall denominator to exact fault-type matches. The ORIGINAL (incorrect)
numbers are preserved in Phase3B_Stage1_Correction_Report's audit trail
and in the delivered Stage-2 results package for the scientific record;
this script now produces the CORRECTED numbers only. False-alarm
statistics (computed from `has_fault=False` shifts) were NOT affected by
this bug and are unchanged by the fix.

Thresholds (trailing-window length N for the frozen-reading detector; M
for the drift detector) are swept over the ALREADY-FROZEN candidate set
{2, 3, 5, 10} (Phase2_Frozen_Experimental_Protocol.md) using DEV/TUNING
seeds ONLY (5000-5009, a fresh range never used for any other Phase 3
design decision). The selected values are then FROZEN and evaluated,
unchanged, on CONFIRMATORY seeds (6000-6029 -- the SAME fresh confirmatory
range used by Experiment 2, so neither experiment's "unseen" claim is
undermined by reuse across experiments within Stage 2).

Readings are quantized (rounded to the nearest 0.5 uSv/h) before any
detector sees them, to test realistic sensor resolution rather than
infinite-precision floats. A dedicated LEGITIMATE STABLE READING scenario
(a genuinely flat, fault-free, low-variance period) is added specifically
to check the frozen-reading detector does not false-positive on correct
but non-varying data.

Results report false alarms (minute AND episode-based, reusing
simulate_corrected.episodes_from_flags), detection delay, recall, and
alarm duration -- consistent with the A3/A4 corrections already applied
to the rest of Phase 3A/B.
"""
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import simulate_corrected as sc

DEV_SEEDS = list(range(5000, 5010))
CONFIRMATORY_SEEDS = list(range(6000, 6030))
CANDIDATE_THRESHOLDS = [2, 3, 5, 10]  # frozen candidate set, Phase2_Frozen_Experimental_Protocol.md
QUANTIZATION_STEP = 0.5  # uSv/h


def quantize(x):
    return np.round(x / QUANTIZATION_STEP) * QUANTIZATION_STEP


def frozen_detector(sensor_q, window_n):
    """Flags minute t if the trailing window_n readings (ending at t) are
    all exactly equal post-quantization -- a suspected stuck/frozen sensor."""
    n = len(sensor_q)
    flags = np.zeros(n, dtype=bool)
    for t in range(window_n - 1, n):
        window = sensor_q[t - window_n + 1:t + 1]
        if np.any(np.isnan(window)):
            continue
        if np.all(window == window[0]):
            flags[t] = True
    return flags


def drift_detector(sensor_q, window_m):
    """Flags minute t if the trailing window_m readings show a STRICTLY
    MONOTONIC trend (all consecutive diffs the same sign and nonzero) --
    a suspected slow sensor drift, distinct from legitimate noise."""
    n = len(sensor_q)
    flags = np.zeros(n, dtype=bool)
    for t in range(window_m - 1, n):
        window = sensor_q[t - window_m + 1:t + 1]
        if np.any(np.isnan(window)):
            continue
        diffs = np.diff(window)
        if len(diffs) > 0 and (np.all(diffs > 0) or np.all(diffs < 0)):
            flags[t] = True
    return flags


def dropout_detector(sensor_raw):
    """Deterministic, no threshold: flags any minute with a NaN reading
    (a 'lost_connection'-pattern detector) -- distinct from frozen/drift,
    which operate on VALID quantized readings only."""
    return np.isnan(sensor_raw)


def generate_legitimate_stable_shift(rng):
    """A genuinely flat, CORRECT dose-rate period (e.g. an idle interval,
    low baseline, minimal procedure activity) -- fault-free, low noise.
    Used only to test for false positives on the frozen-reading detector."""
    room = 'Nuclear Medicine'  # lowest baseline room, plausible idle-adjacent context
    baseline = sc.BASELINE_RATES_USV_H[room] * 0.85  # low procedure intensity
    sensor = np.zeros(sc.SHIFT_MINUTES)
    for t in range(sc.SHIFT_MINUTES):
        noise = rng.normal(1.0, 0.005)  # deliberately low-variance: a genuinely stable period
        sensor[t] = max(0.0, baseline * noise)
    return sensor


def score_fault_type_recall_and_alarms(flags, fault_active, fault_start):
    return sc.score_detector_corrected(flags, fault_active, fault_start)


def tune_on_dev(seeds):
    """Sweep CANDIDATE_THRESHOLDS for frozen_detector (vs frozen_sensor) and
    drift_detector (vs sensor_drift) on dev seeds; select the value that
    maximizes (true-positive episode recall on the TARGET fault) minus
    (false-positive episode rate on fault-free + legitimate-stable
    shifts), a simple, pre-specified utility -- selection rule itself is
    frozen here, before any confirmatory data is touched."""
    scores_by_n = {n: {'frozen_recall': [], 'frozen_fp_rate': []} for n in CANDIDATE_THRESHOLDS}
    scores_by_m = {m: {'drift_recall': [], 'drift_fp_rate': []} for m in CANDIDATE_THRESHOLDS}

    for seed in seeds:
        rng = np.random.default_rng(seed)
        assignments = ['frozen_sensor', 'sensor_drift', None, None, None, None, None]
        rng.shuffle(assignments)
        for fault_type in assignments:
            worker = sc.simulate_one_worker_shift(rng, inject_fault_type=fault_type)
            sensor_q = quantize(worker['sensor_rates'])
            stable = generate_legitimate_stable_shift(rng)
            stable_q = quantize(stable)

            for n in CANDIDATE_THRESHOLDS:
                flags = frozen_detector(sensor_q, n)
                s = score_fault_type_recall_and_alarms(flags, worker['fault_active'], worker['fault_start'])
                if fault_type == 'frozen_sensor':
                    scores_by_n[n]['frozen_recall'].append(s['new_fault_detected'])
                elif fault_type is None:
                    scores_by_n[n]['frozen_fp_rate'].append(s['any_false_episode'])
                stable_flags = frozen_detector(stable_q, n)
                stable_fp = len(sc.episodes_from_flags(stable_flags)) > 0
                scores_by_n[n]['frozen_fp_rate'].append(stable_fp)

            for m in CANDIDATE_THRESHOLDS:
                flags = drift_detector(sensor_q, m)
                s = score_fault_type_recall_and_alarms(flags, worker['fault_active'], worker['fault_start'])
                if fault_type == 'sensor_drift':
                    scores_by_m[m]['drift_recall'].append(s['new_fault_detected'])
                elif fault_type is None:
                    scores_by_m[m]['drift_fp_rate'].append(s['any_false_episode'])

    def utility(recalls, fps):
        r = np.mean(recalls) if recalls else 0.0
        f = np.mean(fps) if fps else 0.0
        return r - f, r, f

    best_n, best_n_stats = None, None
    for n in CANDIDATE_THRESHOLDS:
        u, r, f = utility(scores_by_n[n]['frozen_recall'], scores_by_n[n]['frozen_fp_rate'])
        if best_n is None or u > best_n_stats['utility']:
            best_n, best_n_stats = n, {'utility': u, 'recall': r, 'fp_rate': f}

    best_m, best_m_stats = None, None
    for m in CANDIDATE_THRESHOLDS:
        u, r, f = utility(scores_by_m[m]['drift_recall'], scores_by_m[m]['drift_fp_rate'])
        if best_m is None or u > best_m_stats['utility']:
            best_m, best_m_stats = m, {'utility': u, 'recall': r, 'fp_rate': f}

    return best_n, best_n_stats, best_m, best_m_stats


def evaluate_confirmatory(seeds, frozen_n, drift_m):
    # CORRECTION (post-hoc, see module docstring "DENOMINATOR FIX"): each
    # record now carries its OWN injected fault_type, so summarize() can
    # filter recall to the shifts actually carrying the detector's TARGET
    # fault, instead of any-fault-active('has_fault'), which previously
    # mixed in irrelevant fault types the detector cannot possibly catch.
    results = {'frozen_detector': [], 'drift_detector': [], 'dropout_detector': []}
    legitimate_stable_false_positives = {'frozen_detector': 0, 'drift_detector': 0, 'n_shifts': 0}

    for seed in seeds:
        rng = np.random.default_rng(seed)
        assignments = (['frozen_sensor', 'sensor_drift', 'lost_connection'] + [None] * (sc.N_WORKERS_PER_SEED - 3))
        rng.shuffle(assignments)
        for fault_type in assignments:
            worker = sc.simulate_one_worker_shift(rng, inject_fault_type=fault_type)
            sensor_q = quantize(worker['sensor_rates'])

            flags_f = frozen_detector(sensor_q, frozen_n)
            s_f = score_fault_type_recall_and_alarms(flags_f, worker['fault_active'], worker['fault_start'])
            s_f['injected_fault_type'] = fault_type
            results['frozen_detector'].append(s_f)

            flags_d = drift_detector(sensor_q, drift_m)
            s_d = score_fault_type_recall_and_alarms(flags_d, worker['fault_active'], worker['fault_start'])
            s_d['injected_fault_type'] = fault_type
            results['drift_detector'].append(s_d)

            flags_lc = dropout_detector(worker['sensor_rates'])
            s_lc = score_fault_type_recall_and_alarms(flags_lc, worker['fault_active'], worker['fault_start'])
            s_lc['injected_fault_type'] = fault_type
            results['dropout_detector'].append(s_lc)

            stable = generate_legitimate_stable_shift(rng)
            stable_q = quantize(stable)
            legitimate_stable_false_positives['n_shifts'] += 1
            if len(sc.episodes_from_flags(frozen_detector(stable_q, frozen_n))) > 0:
                legitimate_stable_false_positives['frozen_detector'] += 1
            if len(sc.episodes_from_flags(drift_detector(stable_q, drift_m))) > 0:
                legitimate_stable_false_positives['drift_detector'] += 1

    return results, legitimate_stable_false_positives


def wilson_ci(successes, n, z=1.96):
    """Wilson score 95% CI for a binomial proportion -- appropriate for
    small/moderate n and proportions near 0 or 1, unlike a naive normal
    approximation."""
    if n == 0:
        return None, None
    p = successes / n
    denom = 1 + z ** 2 / n
    center = (p + z ** 2 / (2 * n)) / denom
    half = (z * np.sqrt((p * (1 - p) + z ** 2 / (4 * n)) / n)) / denom
    return float(center - half), float(center + half)


def summarize(scores, target_fault):
    rows = [s for s in scores]
    # CORRECTION: filter to the shifts whose INJECTED fault_type exactly
    # matches target_fault, not any-fault-active. Previously 'frozen_sensor',
    # 'sensor_drift' and 'lost_connection' shifts were all pooled into
    # every detector's recall denominator (has_fault=True for all three),
    # diluting each detector's target-specific recall with fault types it
    # structurally cannot detect. See Phase3B_Stage1_Correction_Report
    # addendum / this script's module docstring for the audit trail.
    faulty_target = [s for s in rows if s.get('injected_fault_type') == target_fault]
    normal = [s for s in rows if not s['has_fault']]
    n_detected = int(np.sum([s['new_fault_detected'] for s in faulty_target])) if faulty_target else 0
    recall = (n_detected / len(faulty_target)) if faulty_target else None
    ci_lo, ci_hi = wilson_ci(n_detected, len(faulty_target)) if faulty_target else (None, None)
    delays = [s['delay_min'] for s in faulty_target if s['new_fault_detected']]
    fa_episodes = float(np.mean([s['n_false_episodes'] for s in normal])) if normal else None
    durations = [d for s in rows for d in s['all_episode_durations']]
    return {
        'target_fault': target_fault, 'n_faulty_target_specific': len(faulty_target), 'n_normal': len(normal),
        'n_detected': n_detected,
        'event_recall_new_detection_only': recall,
        'event_recall_95ci_wilson': [ci_lo, ci_hi],
        'mean_detection_delay_min': float(np.mean(delays)) if delays else None,
        'false_alarm_episodes_per_shift_normal': fa_episodes,
        'mean_alarm_duration_min': float(np.mean(durations)) if durations else None,
    }


def main():
    frozen_n, frozen_stats, drift_m, drift_stats = tune_on_dev(DEV_SEEDS)
    confirmatory_results, stable_fps = evaluate_confirmatory(CONFIRMATORY_SEEDS, frozen_n, drift_m)

    out = {
        'protocol': 'Experiment 4 -- thresholds tuned on dev seeds 5000-5009, frozen, evaluated on confirmatory seeds 6000-6029',
        'threshold_tuning': {
            'frozen_detector_window_n': {'selected': frozen_n, 'dev_stats': frozen_stats, 'candidates_swept': CANDIDATE_THRESHOLDS},
            'drift_detector_window_m': {'selected': drift_m, 'dev_stats': drift_stats, 'candidates_swept': CANDIDATE_THRESHOLDS},
        },
        'confirmatory_results': {
            'frozen_detector_vs_frozen_sensor': summarize(confirmatory_results['frozen_detector'], 'frozen_sensor'),
            'drift_detector_vs_sensor_drift': summarize(confirmatory_results['drift_detector'], 'sensor_drift'),
            'dropout_detector_vs_lost_connection': summarize(confirmatory_results['dropout_detector'], 'lost_connection'),
        },
        'legitimate_stable_reading_false_positive_check': {
            'n_shifts_tested': stable_fps['n_shifts'],
            'frozen_detector_false_positive_rate': stable_fps['frozen_detector'] / stable_fps['n_shifts'],
            'drift_detector_false_positive_rate': stable_fps['drift_detector'] / stable_fps['n_shifts'],
        },
        'quantization_step_usv_h': QUANTIZATION_STEP,
        'justification_of_targets': 'No external operational-tolerance source was identified for a specific target '
                                     'recall/false-alarm rate for these detectors in this round; results are '
                                     'reported descriptively rather than against an asserted target, per the '
                                     'instruction not to assert self-evidently correct numeric targets without support.',
        'disclaimer': 'Characterizes synthetic-fault detectability only; not a claim about real hardware reliability.',
        'denominator_correction_note': 'This results file reflects the CORRECTED fault-specific denominator (see '
                                        'module docstring). The originally-delivered, pre-correction numbers are '
                                        'preserved in experiment4_results_ORIGINAL_PRECORRECTION.json for the audit trail.',
        'raw_per_shift_records': {k: v for k, v in confirmatory_results.items()},
    }

    def _json_default(o):
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return float(o)
        if isinstance(o, np.ndarray):
            return o.tolist()
        raise TypeError(f'{o.__class__.__name__} not JSON serializable')

    with open(os.path.join(os.path.dirname(__file__), '..', 'results', 'raw', 'experiment4_results.json'), 'w') as fh:
        json.dump(out, fh, indent=2, default=_json_default)
    print(json.dumps({k: v for k, v in out.items() if k != 'raw_per_shift_records'}, indent=2, default=_json_default))


if __name__ == '__main__':
    main()
