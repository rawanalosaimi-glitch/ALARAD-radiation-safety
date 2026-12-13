#!/usr/bin/env python3
"""
Experiment 1B — Evidence-Informed Simulator Recalibration.

Investigates, for the grounded rooms only (Cath Lab 1/2/3, Fluoroscopy
Suite), whether replacing the EXISTING, never-sourced distance/shielding
parameter ranges with ranges DERIVED FROM CITED LITERATURE changes the
E1A plausibility result -- WITHOUT tuning anything to match the Saudi
annual mean itself. Each replaced parameter is sourced individually below;
where no source exists, the parameter is left unchanged and flagged.

Sourced parameter changes (both derived independently of the Saudi
benchmark; neither was chosen to make the acceptance check pass):

  - SHIELDING TRANSMISSION: HPS apron-transmission guidance + PMC3965340
    (measured 0.5mm-Pb-equivalent apron transmission by kVp): ~0.02% at
    50 kVp rising to ~6.6% at 140 kVp. For typical interventional
    fluoroscopy kVp (roughly 70-110 kVp), this corresponds to a
    TRANSMISSION FRACTION on the order of 0.005-0.07 (0.5%-7%). The
    EXISTING simulator's `shield` parameter (0.3-0.7, i.e. 30%-70%
    transmission) is, per this evidence, 5-100x more permissive than a
    real 0.5mm-Pb apron -- a large, independently-evidenced discrepancy,
    identified BEFORE this experiment changes anything.
  - DISTANCE: Cardiovascular Journal of Africa, vol. 32 no. 5 (2021):
    measured cardiologist/nurse standing distance approx. 0.6 m during
    cath-lab procedures. The source itself notes imprecision from
    operator movement, so this experiment uses a documented sensitivity
    range (0.4-1.2 m) AROUND the single cited point value, not a false
    point-precision claim, and states this extension explicitly as an
    assumption beyond what the citation itself measured.

NOT changed, for lack of any identified source (explicitly left as-is,
not invented):
  - proc_mult (procedure-intensity multiplier): unchanged, 0.8-1.4.
  - Workload / shift-count-per-year: unchanged, documented ASSUMPTION
    range 180-220 shifts/yr (same as E1A, not newly evidenced here).
  - Beam-on / occupational exposure duration WITHIN a shift (i.e. what
    fraction of the simulated 480-minute shift the worker is actually in
    an active-exposure state, versus idle): NO SOURCE IDENTIFIED. This is
    flagged as the single most consequential missing parameter -- the
    simulator currently implicitly assumes continuous exposure for the
    entire shift, which is almost certainly unrealistic, but this
    experiment does not invent an occupancy/beam-on fraction without a
    cited source. See the results document's "insufficient evidence"
    section.
  - Dosimeter measurement quantity: unchanged documentation (Hp(10)-style,
    per Experiment 1A protocol) -- this is a definitional choice, not a
    numeric parameter to recalibrate.

Uses the SAME held-out seeds (10-29) as E1A for direct comparability (a
historical re-run, not a confirmatory claim on fresh data -- see E1A).
"""
import json
import os
import sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import simulate_corrected as sc

HELDOUT_SEEDS = list(range(10, 30))
SHIFT_COUNTS = [180, 200, 220]
GROUNDED_ROOMS = ['Cath Lab 1', 'Cath Lab 2', 'Cath Lab 3', 'Fluoroscopy Suite']

# Evidence-derived ranges (see module docstring for sources) -- NOT fit to the Saudi mean.
EVIDENCE_SHIELD_RANGE = (0.005, 0.07)   # HPS / PMC3965340 apron transmission, interventional kVp band
EVIDENCE_DIST_RANGE_M = (0.4, 1.2)      # CVJA 2021, point estimate 0.6 m +/- documented sensitivity band

SAUDI_IR_ANNUAL_MEAN_MSV = 1.53
ACCEPT_LOW, ACCEPT_HIGH = 0.3 * SAUDI_IR_ANNUAL_MEAN_MSV, 3.0 * SAUDI_IR_ANNUAL_MEAN_MSV
N_BOOTSTRAP_ANNUAL_DRAWS = 5000
BOOT_RNG = np.random.default_rng(556)  # distinct, fixed, documented bootstrap seed


def simulate_evidence_informed_shift(rng, room):
    """SAME physics formula as simulate_one_worker_shift (simulate_corrected.py),
    with ONLY dist/shield re-sampled from the evidence-derived ranges above;
    proc_mult, noise, and the dose-integration formula are byte-for-byte
    identical to the original. Fault-free only (this experiment concerns
    plausibility of baseline exposure, not fault detection)."""
    baseline_rate = sc.BASELINE_RATES_USV_H[room]
    proc_mult = rng.uniform(0.8, 1.4)                      # UNCHANGED (no source)
    dist = rng.uniform(*EVIDENCE_DIST_RANGE_M)             # EVIDENCE-INFORMED
    shield = rng.uniform(*EVIDENCE_SHIELD_RANGE)           # EVIDENCE-INFORMED
    effective_baseline = baseline_rate * proc_mult

    total = 0.0
    for _ in range(sc.SHIFT_MINUTES):
        noise = rng.normal(1.0, 0.08)
        rate = max(0.0, (effective_baseline / max(0.2, dist ** 2)) * shield * noise)
        total += (rate * (1 / 60.0)) / 1000.0
    return total


def run_seed_set(seeds):
    per_room_shift_doses = {r: [] for r in GROUNDED_ROOMS}
    for seed in seeds:
        rng = np.random.default_rng(seed)
        for widx in range(sc.N_WORKERS_PER_SEED):
            room = GROUNDED_ROOMS[widx % len(GROUNDED_ROOMS)]  # deterministic round-robin, same rng stream consumed
            dose = simulate_evidence_informed_shift(rng, room)
            per_room_shift_doses[room].append(dose)
    return per_room_shift_doses


def bootstrap_annual_distribution(per_shift_doses, shift_count, n_draws=N_BOOTSTRAP_ANNUAL_DRAWS):
    arr = np.array(per_shift_doses)
    draws = BOOT_RNG.choice(arr, size=(n_draws, shift_count), replace=True).sum(axis=1)
    return {'annual_median_msv': float(np.median(draws)), 'annual_mean_msv': float(np.mean(draws)),
            'annual_p05_msv': float(np.percentile(draws, 5)), 'annual_p95_msv': float(np.percentile(draws, 95))}


def main():
    heldout = run_seed_set(HELDOUT_SEEDS)
    pooled_doses = [d for room in GROUNDED_ROOMS for d in heldout[room]]

    dist_200 = bootstrap_annual_distribution(pooled_doses, 200)
    annual_median = dist_200['annual_median_msv']
    in_band = ACCEPT_LOW <= annual_median <= ACCEPT_HIGH

    out = {
        'protocol': 'Experiment 1B -- evidence-informed shield/distance only; see module docstring for exact sources',
        'parameters_changed_and_sourced': {
            'shield_transmission_fraction': {'old_range': [0.3, 0.7], 'new_range': list(EVIDENCE_SHIELD_RANGE),
                                              'source': 'HPS apron-transmission guidance; PMC3965340 measured 0.5mm-Pb apron transmission by kVp'},
            'distance_m': {'old_range': [0.8, 2.5], 'new_range': list(EVIDENCE_DIST_RANGE_M),
                            'source': 'Cardiovascular Journal of Africa vol.32 no.5 (2021), point estimate ~0.6m + documented sensitivity band'},
        },
        'parameters_not_changed_insufficient_evidence': [
            'proc_mult (procedure-intensity multiplier)',
            'workload/shift-count-per-year (kept as E1A\'s documented assumption, 180-220/yr)',
            'beam-on / occupational exposure duration fraction within a shift -- NO SOURCE IDENTIFIED, flagged as the most consequential open gap',
            'dosimeter measurement-position convention beyond the Hp(10)-style documentation choice already made',
        ],
        'raw_per_shift_doses_heldout': heldout,
        'annual_distribution_200_shifts': dist_200,
        'acceptance_check': {
            'saudi_benchmark_msv_per_year_effective_dose': SAUDI_IR_ANNUAL_MEAN_MSV,
            'plausibility_band_msv_per_year': [ACCEPT_LOW, ACCEPT_HIGH],
            'annual_median_msv': annual_median,
            'exact_ratio_to_saudi_benchmark': annual_median / SAUDI_IR_ANNUAL_MEAN_MSV,
            'exact_ratio_to_band_upper_bound': annual_median / ACCEPT_HIGH,
            'within_plausibility_band': bool(in_band),
        },
    }
    with open(os.path.join(os.path.dirname(__file__), '..', 'results', 'raw', 'experiment1b_results.json'), 'w') as fh:
        json.dump(out, fh, indent=2)
    print(json.dumps({k: v for k, v in out.items() if k != 'raw_per_shift_doses_heldout'}, indent=2))


if __name__ == '__main__':
    main()
