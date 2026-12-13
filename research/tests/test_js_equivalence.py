#!/usr/bin/env python3
"""A7 (Stage 2 hardening): JS-to-Python equivalence tests, now portable
(no hardcoded absolute paths — the harness resolves the archived JS
snapshot relative to its own file location) and testing the REAL
computeAnomaly() function directly, not a hand-copied re-implementation of
its branching logic.

Two DISTINCT equivalence claims are tested and reported separately, per
the study protocol’s explicit instruction:

  1. APPLICATION-FUNCTION equivalence (test_application_function_...):
     calls the real, archived computeAnomaly() with representative random
     raw inputs (room, procMult, rate, dur, dist, shield) and compares
     EVERY output field against compute_anomaly_full_port() -- a full,
     line-for-line Python port that INCLUDES the independently confirmed
     double-correction bug (Experiment 3). This is the strongest, most
     direct equivalence claim this test suite makes.
  2. FORMULA-level equivalence, isolated at the classification
     boundaries (test_classification_formula_...): still calls the real
     computeAnomaly(), but with raw inputs ENGINEERED so that its own
     deviation/cumulativeDoseMsv land exactly at/near the 0.5/1.5 and
     0.15/0.35 decision boundaries -- isolating the classification
     sub-formula's boundary behavior specifically, rather than testing
     typical/representative end-to-end behavior.

Run with: python3 -m unittest test_js_equivalence.py -v
Requires: node. The test is SKIPPED, not failed, if node or the archived
JS snapshot is unavailable (portability check, not a correctness claim).
"""
import json
import os
import shutil
import subprocess
import unittest

import numpy as np
import simulate_corrected as sc

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.join(HERE, '..', 'src', 'js_equivalence_harness.mjs')
ARCHIVED_RISK_ENGINE = os.path.join(HERE, '..', 'evaluated_js_source', 'src', 'domain', 'riskEngine.js')


def node_available():
    return (shutil.which('node') is not None
            and os.path.exists(HARNESS)
            and os.path.exists(ARCHIVED_RISK_ENGINE))


@unittest.skipUnless(node_available(), 'node or the archived JS snapshot is not available in this environment')
class TestJsPythonEquivalence(unittest.TestCase):
    def _run_js(self, vectors):
        proc = subprocess.run(['node', HARNESS], input=json.dumps(vectors),
                               capture_output=True, text=True, timeout=30, cwd=HERE)
        self.assertEqual(proc.returncode, 0, msg=f'node harness failed: {proc.stderr}')
        return json.loads(proc.stdout)

    # --- Formula-level: linearForecast() is already a pure, standalone function ---
    def test_linear_forecast_matches_js_on_random_and_edge_cases(self):
        rng = np.random.default_rng(99)
        cases = [list(rng.normal(50, 5, 6)) for _ in range(20)]
        cases.append([10.0] * 6)
        cases.append([1.0, 2, 3, 4, 5, 6])
        cases.append([0.0] * 6)

        out = self._run_js({'linear_forecast_cases': cases, 'application_function_cases': []})

        for points, js_result in zip(cases, out['linear_forecast_results']):
            py_slope, py_next = sc.linear_forecast(points)
            self.assertAlmostEqual(py_slope, js_result['slope'], places=9, msg=f'slope mismatch for {points}')
            for py_v, js_v in zip(py_next, js_result['next']):
                self.assertAlmostEqual(py_v, js_v, places=9, msg=f'forecast point mismatch for {points}')

    # --- APPLICATION-FUNCTION equivalence: the real computeAnomaly(), full pipeline, bug included ---
    def test_application_function_full_pipeline_matches_js(self):
        rng = np.random.default_rng(321)
        rooms = list(sc.BASELINE_RATES_USV_H.keys())
        cases = []
        for _ in range(30):
            room = rooms[rng.integers(0, len(rooms))]
            cases.append({
                'room': room,
                'procMult': float(rng.uniform(0.8, 1.4)),
                'rate': float(rng.uniform(5, 300)),
                'dur': float(rng.uniform(5, 120)),
                'dist': float(rng.uniform(0.8, 2.5)),
                'shield': float(rng.uniform(0.3, 0.7)),
            })

        out = self._run_js({'linear_forecast_cases': [], 'application_function_cases': cases})

        for c, js_r in zip(cases, out['application_function_results']):
            py_r = sc.compute_anomaly_full_port(c['room'], c['procMult'], c['rate'], c['dur'], c['dist'], c['shield'])
            for field in ('baseline', 'effectiveRate', 'cumulativeDoseMsv', 'deviation'):
                self.assertAlmostEqual(py_r[field], js_r[field], places=6,
                                        msg=f'{field} mismatch for {c}: py={py_r[field]} js={js_r[field]}')
            self.assertEqual(py_r['riskClass'], js_r['riskClass'], msg=f'riskClass mismatch for {c}')
            for py_s, js_s in zip(py_r['series'], js_r['series']):
                self.assertAlmostEqual(py_s, js_s, places=3, msg=f'series mismatch for {c}')
            self.assertAlmostEqual(py_r['forecast_slope'], js_r['forecast_slope'], places=3, msg=f'forecast_slope mismatch for {c}')
            for py_f, js_f in zip(py_r['forecast_next'], js_r['forecast_next']):
                self.assertAlmostEqual(py_f, js_f, places=3, msg=f'forecast_next mismatch for {c}')

    # --- FORMULA-level, isolated at the classification boundaries: still the real function, engineered inputs ---
    def test_classification_formula_matches_js_at_boundary_cases(self):
        room, proc_mult = 'CT Suite', 1.0
        baseline = sc.BASELINE_RATES_USV_H[room] * proc_mult
        dist, shield = 1.0, 1.0  # chosen so dist^2=1, shield=1 -> cumulativeDoseMsv = rate*dur/60/1000 exactly

        cases = []
        for deviation in (-0.9, 0.0, 0.499, 0.5, 0.500001, 1.0, 1.499, 1.5, 1.500001, 3.0):
            rate = baseline * (1 + deviation)
            for dose_target in (0.0, 0.149, 0.15, 0.150001, 0.2, 0.349, 0.35, 0.350001, 1.0):
                dur = dose_target * 60000.0 / rate if rate != 0 else 0.001
                cases.append({'room': room, 'procMult': proc_mult, 'rate': rate, 'dur': dur, 'dist': dist, 'shield': shield})

        out = self._run_js({'linear_forecast_cases': [], 'application_function_cases': cases})

        for c, js_r in zip(cases, out['application_function_results']):
            py_r = sc.compute_anomaly_full_port(c['room'], c['procMult'], c['rate'], c['dur'], c['dist'], c['shield'])
            self.assertEqual(py_r['riskClass'], js_r['riskClass'],
                              msg=f'classification boundary mismatch for {c}: py={py_r["riskClass"]} js={js_r["riskClass"]}')
            self.assertAlmostEqual(py_r['deviation'], js_r['deviation'], places=6, msg=f'deviation mismatch for {c}')
            self.assertAlmostEqual(py_r['cumulativeDoseMsv'], js_r['cumulativeDoseMsv'], places=6, msg=f'cumulativeDoseMsv mismatch for {c}')


if __name__ == '__main__':
    unittest.main()
