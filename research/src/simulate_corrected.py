#!/usr/bin/env python3
"""
Phase 3A/3B-Stage-1 corrected simulator — a SEPARATE version, not a
modification of the original predictive_sim/simulate.py (which remains
frozen and unmodified in both prior research archives). Implements the
methodological corrections approved for Phase 3A, PLUS the eight mandatory
final corrections (A1-A8) required by the evaluation protocol
before Phase 3B Stage 1 (Experiments 1 and 3 only) could be authorized:

  A1 (Phase 3A). Independent, fault-free calibration data for the z-score
      detector (removes train/test leakage entirely, by construction).
  A2 (Phase 3A + final correction). Forecasts scored at 1-, 2- and
      3-minute horizons separately, with no oracle access to fault labels
      in the forecasting path. Coverage is now reported in six mutually
      exclusive/nested categories: eligible opportunities, predictions
      issued, operational abstentions (split: missing current reading vs
      insufficient history/recovery), missing evaluation targets, and
      scored predictions — plus a separate normal-vs-fault-period
      performance breakdown (fault_active used only for this post-hoc
      reporting split, never inside the forecasting decision itself).
  A3 (Phase 3A + final correction). Alarm-episode state machine, with the
      reset-gap boundary now made internally consistent and explicitly
      documented (see episodes_from_flags docstring), tested at 4/5/6-
      minute gaps. Event detection now distinguishes a NEW detection
      (an alarm episode that starts within the fault window) from
      PRE-EXISTING alarm coverage (an episode already running before the
      fault began that happens to span into it) — a pre-existing alarm is
      never counted as successful detection of the fault that followed it.
  A4 (final correction). Alarm statistics now separately report: episodes
      per shift, the proportion of shifts containing at least one false
      episode, episode-weighted mean duration, and the full distribution
      of alarm durations (not just the mean).
  A5 (final correction). The true/estimated dose split is preserved
      exactly as before. handover_error is explicitly documented (not
      silently modeled) as an ATTRIBUTION-LOSS PROXY: it reduces the
      SOURCE worker's recorded (sensor) dose without crediting a specific
      recipient worker's record, because this simulator has no
      worker-to-worker record-transfer mechanism. This is a disclosed
      simplification, not a full source/recipient attribution model.
  A6 (final correction). Raw per-seed, per-worker, per-fault, per-horizon
      results are exported by run_corrected_baseline.py (not aggregated
      away), and per-shift metrics are retained so that paired comparisons
      across detectors/forecasters (same shift, same seed) remain possible.
  A8 (final correction, documentation only — no code change needed here).
      Article 154's exact wording (age 75 AND 30-years-post-cessation,
      not OR) is corrected in all regulatory documents; it does not affect
      this simulation code.

This file does not re-run the original seven Phase 2 confirmatory
experiments wholesale — it supplies the corrected simulation/scoring
primitives that Experiment 1 (Simulator Recalibration) and Experiment 3
(Cumulative Dose Calculation) are built on in Phase 3B Stage 1, plus the
Phase 3A baseline re-run itself, on the ORIGINAL (Phase 1) calibration.
No algorithm is tuned on held-out data anywhere in this file.
"""
import numpy as np

# ---- constants copied verbatim from src/domain/riskEngine.js (read-only reference) ----
BASELINE_RATES_USV_H = {
    'Cath Lab 1': 90, 'Cath Lab 2': 85, 'Cath Lab 3': 92,
    'Fluoroscopy Suite': 70, 'Nuclear Medicine': 35,
    'PET/CT Suite': 45, 'CT Suite': 55,
}
DEV_MED, DEV_HIGH = 0.5, 1.5
DOSE_MED_MSV, DOSE_HIGH_MSV = 0.15, 0.35

ROOMS = list(BASELINE_RATES_USV_H.keys())
FAULT_TYPES = ['shielding_failure', 'leakage_spike', 'sensor_drift', 'frozen_sensor', 'lost_connection', 'handover_error']
FAULT_CATEGORY = {  # A3/A4/A5: explicit physical vs measurement vs attribution split
    'shielding_failure': 'physical',
    'leakage_spike': 'physical',
    'sensor_drift': 'measurement',
    'frozen_sensor': 'measurement',
    'lost_connection': 'measurement',
    # A5: handover_error is an ATTRIBUTION-LOSS PROXY — see module docstring.
    # It is not a full two-worker (source/recipient) attribution model.
    'handover_error': 'attribution',
}
SHIFT_MINUTES = 480
N_WORKERS_PER_SEED = 14
N_SEEDS = 30

# A3 FIX — exact boundary, now made internally consistent and documented:
# a gap of ALARM_RESET_GAP minutes or FEWER between two flagged runs is
# merged into one continuing episode; a gap of MORE than ALARM_RESET_GAP
# minutes ends the episode. With ALARM_RESET_GAP=5: gaps of 1-5 minutes
# merge; a gap of 6+ minutes splits into a new episode. (The original
# Phase 3A draft code terminated at clear_run >= 5, i.e. a gap of exactly
# 5 did NOT merge — inconsistent with the stated "5 minutes or fewer"
# rule. Fixed here to clear_run > ALARM_RESET_GAP.)
ALARM_RESET_GAP = 5
MIN_HISTORY_FOR_FORECAST = 6  # abstain unless this many valid (non-NaN) raw observations are available


def linear_forecast(points):
    """Exact port of riskEngine.js linearForecast(): OLS over the series."""
    n = len(points)
    xs = np.arange(n)
    xm, ym = xs.mean(), np.mean(points)
    den = np.sum((xs - xm) ** 2)
    slope = 0.0 if den == 0 else np.sum((xs - xm) * (np.array(points) - ym)) / den
    intercept = ym - slope * xm
    return slope, [intercept + slope * (n + k) for k in range(3)]


def current_system_detect(rate, baseline, cumulative_dose_msv):
    """Exact port of riskEngine.js computeAnomaly()'s classification branch — UNCHANGED from Phase 1."""
    deviation = (rate - baseline) / baseline
    if deviation < DEV_MED and cumulative_dose_msv < DOSE_MED_MSV:
        return 'low', deviation
    elif deviation < DEV_HIGH and cumulative_dose_msv < DOSE_HIGH_MSV:
        return 'med', deviation
    else:
        return 'high', deviation


def threshold_only_detect(rate, fixed_threshold_usv_h):
    return 'high' if rate > fixed_threshold_usv_h else 'low'


def simulate_one_worker_shift(rng, inject_fault_type=None):
    """UNCHANGED from Phase 1's simulate.py — same physics, same fault
    mechanisms, same fault-timing distribution (fault_start in [100,360)),
    preserved exactly so Phase 1 vs Phase 3A/3B-Stage-1 results are
    comparable. A5: handover_error remains a single-worker attribution-loss
    proxy (see module docstring) — not changed by this round of fixes."""
    room = rng.choice(ROOMS)
    baseline_rate = BASELINE_RATES_USV_H[room]
    proc_mult = rng.uniform(0.8, 1.4)
    dist = rng.uniform(0.8, 2.5)
    shield = rng.uniform(0.3, 0.7)
    effective_baseline = baseline_rate * proc_mult

    true_rates = np.zeros(SHIFT_MINUTES)
    sensor_rates = np.zeros(SHIFT_MINUTES)
    fault_active = np.zeros(SHIFT_MINUTES, dtype=bool)
    fault_start = None
    fault_end = None

    if inject_fault_type is not None:
        fault_start = int(rng.integers(100, SHIFT_MINUTES - 120))
        fault_duration = int(rng.integers(20, 90))
        fault_end = min(SHIFT_MINUTES, fault_start + fault_duration)
        fault_active[fault_start:fault_end] = True

    frozen_value = None
    for t in range(SHIFT_MINUTES):
        noise = rng.normal(1.0, 0.08)
        base = max(0.0, (effective_baseline / max(0.2, dist ** 2)) * shield * noise)
        true_rates[t] = base  # PHYSICAL ground truth: never corrupted by a measurement/attribution fault
        reading = base

        if fault_active[t]:
            f = inject_fault_type
            frac = (t - fault_start) / max(1, (fault_end - fault_start))
            if f == 'shielding_failure':
                reading = base / max(shield, 0.15) * 0.95
                true_rates[t] = reading  # PHYSICAL fault: the worker's real exposure actually changes
            elif f == 'leakage_spike':
                reading = base * rng.uniform(2.5, 4.0)
                true_rates[t] = reading  # PHYSICAL fault: real exposure actually changes
            elif f == 'sensor_drift':
                reading = base * (1.0 + 0.6 * frac)  # MEASUREMENT fault: true_rates[t] stays = base
            elif f == 'frozen_sensor':
                if frozen_value is None:
                    frozen_value = reading
                reading = frozen_value  # MEASUREMENT fault: true_rates[t] stays = base
            elif f == 'lost_connection':
                reading = np.nan  # MEASUREMENT fault: true_rates[t] stays = base (exposure continues, unmeasured)
            elif f == 'handover_error':
                # ATTRIBUTION-LOSS PROXY (A5, documented, not a two-worker model):
                # the source worker's RECORDED dose is undercounted; no
                # specific recipient worker's record is credited here.
                reading = base * rng.uniform(0.05, 0.3)

        sensor_rates[t] = reading

    return {
        'room': room, 'baseline': effective_baseline,
        'true_rates': true_rates, 'sensor_rates': sensor_rates,
        'fault_active': fault_active, 'fault_type': inject_fault_type,
        'fault_start': fault_start, 'fault_end': fault_end,
        'fault_category': FAULT_CATEGORY.get(inject_fault_type),
        'dist': dist, 'shield': shield,
    }


def generate_independent_calibration_series(rng_calib, room, proc_mult, dist, shield, n_minutes=192):
    """A1 fix: a completely separate, deliberately fault-free series for the
    SAME worker's geometry (so the z-score baseline is still personalized),
    generated from an independent random stream so it cannot share any
    minute with the evaluated shift and cannot possibly contain a fault —
    this removes the leakage risk by construction, not by filtering."""
    effective_baseline = BASELINE_RATES_USV_H[room] * proc_mult
    vals = np.zeros(n_minutes)
    for t in range(n_minutes):
        noise = rng_calib.normal(1.0, 0.08)
        vals[t] = max(0.0, (effective_baseline / max(0.2, dist ** 2)) * shield * noise)
    return vals


def episodes_from_flags(flags, reset_gap=ALARM_RESET_GAP):
    """A3 FIX: alarm-episode state machine, with the boundary now
    consistent with its documentation (see ALARM_RESET_GAP above): a gap
    of `reset_gap` minutes or FEWER between flagged runs is merged into
    one continuing episode; a gap of MORE than `reset_gap` minutes ends
    the episode. (Previously: clear_run >= reset_gap ended the episode,
    meaning a gap of exactly reset_gap minutes did NOT merge — the
    inconsistency flagged by the independent review. Fixed to
    clear_run > reset_gap.)"""
    n = len(flags)
    episodes = []
    in_ep, ep_start, last_true, clear_run = False, None, None, 0
    for t in range(n):
        if flags[t]:
            if not in_ep:
                in_ep, ep_start = True, t
            last_true, clear_run = t, 0
        elif in_ep:
            clear_run += 1
            if clear_run > reset_gap:  # FIXED boundary (was >=)
                episodes.append((ep_start, last_true))
                in_ep, clear_run = False, 0
    if in_ep:
        episodes.append((ep_start, last_true))
    return episodes  # list of (start, end) inclusive


def run_detection_trial_corrected(worker, fixed_threshold_usv_h, rng_calib):
    """A1 fix applied: z-score mu/sigma now fit on an INDEPENDENT calibration
    series, never on any part of the evaluated shift. All three detectors
    are then scored identically over the FULL 480-minute shift (no
    train/test split needed in the evaluated data at all, since there is
    no shared data to leak from)."""
    sensor = worker['sensor_rates']
    baseline = worker['baseline']
    n = len(sensor)

    calib_series = generate_independent_calibration_series(
        rng_calib, worker['room'], baseline / BASELINE_RATES_USV_H[worker['room']],
        worker['dist'], worker['shield'])
    mu, sigma = np.mean(calib_series), np.std(calib_series) + 1e-9

    true_cumulative_dose = 0.0
    estimated_cumulative_dose = 0.0
    unaccounted_true_dose_msv = 0.0  # A4(dose)/A5: true exposure that occurred during a measurement gap

    results = {name: {'flags': np.zeros(n, dtype=bool)} for name in ('current_system', 'threshold_only', 'simple_zscore_ml')}

    for t in range(n):
        rate = sensor[t]
        true_cumulative_dose += (worker['true_rates'][t] * (1 / 60.0)) / 1000.0  # ALWAYS integrates true physical exposure

        if np.isnan(rate):
            # do NOT silently treat the gap as zero dose — track what was actually missed
            unaccounted_true_dose_msv += (worker['true_rates'][t] * (1 / 60.0)) / 1000.0
            continue  # no operational detector can act on data it never received

        estimated_cumulative_dose += (rate * (1 / 60.0)) / 1000.0

        cls, _ = current_system_detect(rate, baseline, estimated_cumulative_dose)
        results['current_system']['flags'][t] = cls == 'high'

        cls2 = threshold_only_detect(rate, fixed_threshold_usv_h)
        results['threshold_only']['flags'][t] = cls2 == 'high'

        z = (rate - mu) / sigma
        results['simple_zscore_ml']['flags'][t] = abs(z) > 3.0

    return results, true_cumulative_dose, estimated_cumulative_dose, unaccounted_true_dose_msv


def score_detector_corrected(flags, fault_active, fault_start):
    """A3 FIX (event detection): a PRE-EXISTING alarm episode — one that
    started before the fault began and is still running when the fault
    starts — is never counted as successful detection of the fault that
    followed it. Only a NEW episode (one that starts within the fault
    window) counts as a detection, with detection_delay_min defined
    consistently as (new episode's start minute - fault_start) for that
    episode only. Pre-existing alarm coverage is reported separately."""
    has_fault = fault_active.any()
    all_episodes = episodes_from_flags(flags)
    false_alarm_minutes = int(np.sum(flags & ~fault_active))

    pre_existing_alarm_active = False
    new_fault_detected = False
    delay = None
    fault_end = None

    if has_fault:
        fault_indices = np.where(fault_active)[0]
        fault_end = int(fault_indices[-1]) + 1

        # Pre-existing: an episode that started strictly before fault_start
        # and is still running (end >= fault_start), i.e. it was already
        # alarming when the fault began — not triggered BY this fault.
        pre_existing_eps = [e for e in all_episodes if e[0] < fault_start <= e[1]]
        pre_existing_alarm_active = len(pre_existing_eps) > 0

        # New detection: an episode whose START falls within the fault
        # window — i.e. the alarm state transitioned from off to on
        # because of (or during) this fault, not before it.
        new_eps = [e for e in all_episodes if fault_start <= e[0] < fault_end]
        new_fault_detected = len(new_eps) > 0
        if new_fault_detected:
            delay = new_eps[0][0] - fault_start

    false_episodes = [e for e in all_episodes if not fault_active[e[0]:e[1] + 1].any()]
    durations = [e[1] - e[0] + 1 for e in all_episodes]
    false_durations = [e[1] - e[0] + 1 for e in false_episodes]

    return {
        'has_fault': has_fault,
        'new_fault_detected': new_fault_detected,
        'pre_existing_alarm_active': pre_existing_alarm_active,
        'delay_min': delay,
        'false_alarm_minutes': false_alarm_minutes,
        'n_episodes_total': len(all_episodes),
        'n_false_episodes': len(false_episodes),
        'any_false_episode': len(false_episodes) > 0,
        'false_episode_durations': false_durations,
        'all_episode_durations': durations,
    }


def run_forecast_trial_corrected(worker):
    """A2 FIX (forecast coverage): reports six mutually-exclusive-or-nested
    categories per horizon, instead of only a single 'abstentions' counter
    that previously counted missing targets only:

      eligible          = every t with t+h < n (the shift is long enough
                           to in-principle evaluate this horizon)
      issued            = eligible AND a forecast was actually computed
                           (current reading present AND enough valid
                           trailing history)
      abstained_missing_current = eligible but sensor[t] itself is NaN
      abstained_insufficient_history = eligible, sensor[t] present, but
                           fewer than MIN_HISTORY_FOR_FORECAST valid
                           trailing readings (includes the recovery
                           period right after any gap)
      missing_target    = issued, but the target at t+h is NaN (cannot
                           be scored; NOT treated as zero error)
      scored            = issued AND target available -> contributes to MAE

      issued = abstained_missing_current + abstained_insufficient_history
               is NOT the decomposition; rather:
      eligible = abstained_missing_current + abstained_insufficient_history + issued
      issued   = missing_target + scored

    fault_active is used ONLY to label each SCORED prediction as
    'fault_period' or 'normal_period' for reporting — never to change
    forecasting or abstention behavior (no oracle access, per A2)."""
    sensor = worker['sensor_rates']
    fault_active = worker['fault_active']
    n = len(sensor)
    errors = {m: {h: {'normal': [], 'fault': []} for h in (1, 2, 3)} for m in ('current_linear', 'persistence', 'moving_avg')}
    coverage = {h: {'eligible': 0, 'issued': 0, 'abstained_missing_current': 0,
                     'abstained_insufficient_history': 0, 'missing_target': 0, 'scored': 0}
                for h in (1, 2, 3)}

    raw_history = []  # ONLY real, observed (non-NaN) readings — never a carried-forward stale value
    for t in range(n):
        rate = sensor[t]
        current_missing = np.isnan(rate)
        if not current_missing:
            raw_history.append(rate)
        else:
            raw_history = []  # a gap breaks the trailing window entirely; forecasting resumes only once
            # MIN_HISTORY_FOR_FORECAST fresh, real readings have accumulated again (recovery period)

        has_enough_history = (not current_missing) and len(raw_history) >= MIN_HISTORY_FOR_FORECAST
        issue_prediction = has_enough_history

        if issue_prediction:
            trailing6 = raw_history[-MIN_HISTORY_FOR_FORECAST:]
            _, forecast3 = linear_forecast(trailing6)
            last_val = trailing6[-1]
            mavg = np.mean(trailing6)

        for h in (1, 2, 3):
            target_idx = t + h
            if target_idx >= n:
                continue  # not an eligible opportunity at all (shift too short for this horizon here)
            coverage[h]['eligible'] += 1

            if current_missing:
                coverage[h]['abstained_missing_current'] += 1
                continue
            if not has_enough_history:
                coverage[h]['abstained_insufficient_history'] += 1
                continue

            coverage[h]['issued'] += 1
            actual = sensor[target_idx]
            if np.isnan(actual):
                coverage[h]['missing_target'] += 1
                continue  # cannot score against a missing reading — not treated as zero error

            coverage[h]['scored'] += 1
            period = 'fault' if fault_active[t] or fault_active[target_idx] else 'normal'
            errors['current_linear'][h][period].append(abs(forecast3[h - 1] - actual))
            errors['persistence'][h][period].append(abs(last_val - actual))
            errors['moving_avg'][h][period].append(abs(mavg - actual))

    return errors, coverage


# ---------------------------------------------------------------------------
# A7 (Stage 2 hardening): a FULL, line-for-line port of riskEngine.js's
# seededSeries() and computeAnomaly() -- INCLUDING the independently
# confirmed double-correction bug in cumulativeDoseMsv (Experiment 3). This
# exists ONLY so the JS-Python equivalence test can verify APPLICATION-
# FUNCTION equivalence (does the real computeAnomaly() match this full port,
# bug included) as distinct from the FORMULA-level classification-branch
# check. It is never used by the corrected simulator or by any detector
# above -- current_system_detect() deliberately does NOT reproduce the bug.
# ---------------------------------------------------------------------------
def seeded_series(seed, n):
    """Exact port of riskEngine.js seededSeries()."""
    x = (seed % 97) + 1
    out = []
    for _ in range(n):
        x = (x * 13 + 7) % 97
        out.append((x / 97) * 0.6 + 0.7)
    return out


def compute_anomaly_full_port(room, proc_mult, rate, dur, dist, shield):
    """Exact, full port of riskEngine.js computeAnomaly() -- the WHOLE
    function, bug included. Used only for the application-function
    equivalence test; never used operationally."""
    baseline = BASELINE_RATES_USV_H.get(room, 60) * proc_mult
    dist_corrected = rate / max(0.2, dist * dist)
    effective_rate = dist_corrected * shield
    cumulative_dose_msv = (effective_rate * (dur / 60.0)) / 1000.0
    deviation = (rate - baseline) / baseline

    if deviation < 0.5 and cumulative_dose_msv < 0.15:
        risk_class = 'low'
    elif deviation < 1.5 and cumulative_dose_msv < 0.35:
        risk_class = 'med'
    else:
        risk_class = 'high'

    seed = round(rate * 7 + dur * 3 + dist * 11 + len(room) * 17)
    series = [round(baseline * m / 1000.0 * (dur / 60.0), 4) for m in seeded_series(seed, 6)]
    series.append(round(cumulative_dose_msv, 4))
    forecast_slope, forecast_next = linear_forecast(series)

    return {
        'baseline': baseline, 'effectiveRate': effective_rate, 'cumulativeDoseMsv': cumulative_dose_msv,
        'deviation': deviation, 'riskClass': risk_class, 'series': series,
        'forecast_slope': forecast_slope, 'forecast_next': forecast_next,
    }
