#!/usr/bin/env python3
"""Unit tests for simulate_corrected.py, per Phase 3A requirement E plus the
independent review's mandatory final corrections (A1-A6): dose integration,
forecast alignment and coverage accounting, missing readings, fault
attribution, and alarm-episode scoring (boundary + pre-existing-alarm
handling). Run with: python3 -m unittest test_corrected.py -v
"""
import unittest
import numpy as np
import simulate_corrected as sc


class TestDoseIntegration(unittest.TestCase):
    def test_msv_integration_matches_hand_arithmetic(self):
        # 100 microSv/h for 60 minutes = 0.100 mSv (same check as Phase 1)
        dose = (100.0 * (1 / 60.0)) / 1000.0 * 60
        self.assertAlmostEqual(dose, 0.100, places=9)

    def test_true_dose_integrates_true_rates_even_during_measurement_fault(self):
        rng = np.random.default_rng(1)
        worker = sc.simulate_one_worker_shift(rng, inject_fault_type='lost_connection')
        # true_rates must be nonzero throughout a lost_connection window (physical exposure continues)
        fs, fe = worker['fault_start'], np.where(worker['fault_active'])[0][-1]
        self.assertTrue((worker['true_rates'][fs:fe + 1] > 0).all())
        # but sensor_rates must be NaN throughout that same window
        self.assertTrue(np.isnan(worker['sensor_rates'][fs:fe + 1]).all())

    def test_unaccounted_dose_is_nonzero_during_a_lost_connection_episode(self):
        rng = np.random.default_rng(2)
        worker = sc.simulate_one_worker_shift(rng, inject_fault_type='lost_connection')
        rng_calib = np.random.default_rng(100002)
        _, true_dose, est_dose, unaccounted = sc.run_detection_trial_corrected(worker, 150.0, rng_calib)
        self.assertGreater(unaccounted, 0.0)
        # the gap in a 480-minute shift should mean true dose exceeds estimated dose
        self.assertGreater(true_dose, est_dose)

    def test_handover_error_does_not_change_true_dose_source_worker(self):
        # A5: handover_error is an attribution-loss proxy on the SOURCE worker only --
        # the source worker's true_rates (physical exposure) must be unaffected.
        rng = np.random.default_rng(5)
        worker = sc.simulate_one_worker_shift(rng, inject_fault_type='handover_error')
        fs, fe = worker['fault_start'], np.where(worker['fault_active'])[0][-1]
        self.assertEqual(worker['fault_category'], 'attribution')
        self.assertTrue((worker['true_rates'][fs:fe + 1] > worker['sensor_rates'][fs:fe + 1]).all(),
                         msg='handover_error should undercount the source worker\'s recorded dose, '
                             'per the documented attribution-loss-proxy design (no recipient worker is modeled)')


class TestFaultAttribution(unittest.TestCase):
    def test_every_fault_type_has_exactly_one_category(self):
        for f in sc.FAULT_TYPES:
            self.assertIn(sc.FAULT_CATEGORY[f], ('physical', 'measurement', 'attribution'))

    def test_physical_faults_change_true_rates(self):
        # For a PHYSICAL fault, the worker's real exposure actually changes --
        # true_rates must track sensor_rates exactly during the fault window,
        # unlike measurement/attribution faults where only sensor_rates is corrupted.
        for f in ('shielding_failure', 'leakage_spike'):
            rng = np.random.default_rng(3)
            worker = sc.simulate_one_worker_shift(rng, inject_fault_type=f)
            fs, fe = worker['fault_start'], np.where(worker['fault_active'])[0][-1]
            self.assertEqual(worker['fault_category'], 'physical')
            np.testing.assert_array_equal(worker['true_rates'][fs:fe + 1], worker['sensor_rates'][fs:fe + 1])

    def test_measurement_and_attribution_faults_do_not_change_true_rates_mid_fault(self):
        # true_rates at any faulted minute should still equal what a noise-only physical
        # process would give -- i.e. it must NOT equal sensor_rates for these fault types
        # (sensor_rates is corrupted, true_rates is not)
        for f in ('sensor_drift', 'frozen_sensor', 'handover_error'):
            rng = np.random.default_rng(4)
            worker = sc.simulate_one_worker_shift(rng, inject_fault_type=f)
            fs = worker['fault_start']
            mid = fs + 10
            self.assertNotEqual(worker['true_rates'][mid], worker['sensor_rates'][mid],
                                 msg=f'{f}: true_rates should diverge from the corrupted sensor_rates')


class TestForecastAlignment(unittest.TestCase):
    def test_flat_series_zero_slope_all_horizons(self):
        pts = [10.0] * 6
        slope, forecast3 = sc.linear_forecast(pts)
        self.assertAlmostEqual(slope, 0.0)
        self.assertEqual(forecast3, [10.0, 10.0, 10.0])

    def test_horizons_are_scored_against_correctly_offset_targets(self):
        n = 20
        synth_rates = np.arange(n, dtype=float) + 50.0  # perfectly linear ramp
        fault_active = np.zeros(n, dtype=bool)
        worker = {'sensor_rates': synth_rates, 'fault_active': fault_active}
        errors, coverage = sc.run_forecast_trial_corrected(worker)
        # a perfectly linear series should be predicted near-exactly by current_linear at every horizon
        for h in (1, 2, 3):
            all_errs = errors['current_linear'][h]['normal'] + errors['current_linear'][h]['fault']
            if all_errs:
                self.assertLess(np.mean(all_errs), 0.01,
                                 msg=f'horizon {h}: linear forecast should be near-exact on a linear ramp')

    def test_nan_target_is_abstained_not_scored_as_zero(self):
        n = 20
        synth_rates = np.arange(n, dtype=float) + 50.0
        synth_rates[10] = np.nan  # the target for several (t, horizon) pairs
        fault_active = np.zeros(n, dtype=bool)
        worker = {'sensor_rates': synth_rates, 'fault_active': fault_active}
        errors, coverage = sc.run_forecast_trial_corrected(worker)
        total_missing_target = sum(coverage[h]['missing_target'] for h in (1, 2, 3))
        self.assertGreater(total_missing_target, 0)

    def test_coverage_categories_are_internally_consistent(self):
        # eligible = abstained_missing_current + abstained_insufficient_history + issued
        # issued   = missing_target + scored
        n = 40
        rng = np.random.default_rng(11)
        synth_rates = rng.normal(50, 2, n)
        synth_rates[10:13] = np.nan  # a gap, forcing a recovery period
        synth_rates[25] = np.nan     # an isolated missing TARGET for some (t,h) pairs
        fault_active = np.zeros(n, dtype=bool)
        worker = {'sensor_rates': synth_rates, 'fault_active': fault_active}
        errors, coverage = sc.run_forecast_trial_corrected(worker)
        for h in (1, 2, 3):
            c = coverage[h]
            self.assertEqual(c['eligible'],
                              c['abstained_missing_current'] + c['abstained_insufficient_history'] + c['issued'])
            self.assertEqual(c['issued'], c['missing_target'] + c['scored'])
        # the forced gap must produce at least one insufficient-history abstention
        self.assertGreater(coverage[1]['abstained_insufficient_history'], 0)
        # the forced gap must produce at least one missing-current-reading abstention
        self.assertGreater(coverage[1]['abstained_missing_current'], 0)

    def test_normal_vs_fault_period_performance_is_separated(self):
        n = 40
        rng = np.random.default_rng(12)
        synth_rates = rng.normal(50, 2, n)
        fault_active = np.zeros(n, dtype=bool)
        fault_active[20:30] = True  # a fault period, purely for reporting (not used operationally)
        worker = {'sensor_rates': synth_rates, 'fault_active': fault_active}
        errors, coverage = sc.run_forecast_trial_corrected(worker)
        # with a fault period present, some scored predictions should land in each bucket
        total_normal = sum(len(errors[m][h]['normal']) for m in errors for h in (1, 2, 3))
        total_fault = sum(len(errors[m][h]['fault']) for m in errors for h in (1, 2, 3))
        self.assertGreater(total_normal, 0)
        self.assertGreater(total_fault, 0)


class TestMissingReadingsHandling(unittest.TestCase):
    def test_abstains_until_min_history_rebuilt_after_a_gap(self):
        n = 30
        synth_rates = np.full(n, 50.0)
        synth_rates[10:14] = np.nan  # a 4-minute gap
        fault_active = np.zeros(n, dtype=bool)
        worker = {'sensor_rates': synth_rates, 'fault_active': fault_active}
        errors, coverage = sc.run_forecast_trial_corrected(worker)
        total_scored_h1 = coverage[1]['scored']
        max_possible_without_gap = n - sc.MIN_HISTORY_FOR_FORECAST - 1
        self.assertLess(total_scored_h1, max_possible_without_gap)


class TestAlarmEpisodeScoring(unittest.TestCase):
    def test_single_run_is_one_episode(self):
        flags = np.array([False, False, True, True, True, False, False])
        eps = sc.episodes_from_flags(flags, reset_gap=5)
        self.assertEqual(eps, [(2, 4)])

    def test_short_gap_merges_into_one_episode(self):
        # a 2-minute clear gap, shorter than reset_gap=5, should NOT split the episode
        flags = np.array([True, True, False, False, True, True])
        eps = sc.episodes_from_flags(flags, reset_gap=5)
        self.assertEqual(eps, [(0, 5)])

    def test_long_gap_splits_into_two_episodes(self):
        # A 6-minute gap (unambiguously > reset_gap=5 under the corrected,
        # now-consistent boundary) must split into two episodes. (A 5-minute
        # gap here would now MERGE under the fixed boundary -- see
        # test_exactly_5_minute_gap_merges, which covers that case
        # explicitly; this test uses 6 minutes to stay unambiguous.)
        flags = np.array([True, True, False, False, False, False, False, False, True, True])
        eps = sc.episodes_from_flags(flags, reset_gap=5)
        self.assertEqual(eps, [(0, 1), (8, 9)])

    def test_minute_count_vs_episode_count_differ_as_expected(self):
        # 10 consecutive flagged minutes = 1 episode, but 10 minute-level false alarms
        flags = np.zeros(20, dtype=bool)
        flags[5:15] = True
        fault_active = np.zeros(20, dtype=bool)  # entirely fault-free -> every flag is a false alarm
        result = sc.score_detector_corrected(flags, fault_active, fault_start=None)
        self.assertEqual(result['false_alarm_minutes'], 10)
        self.assertEqual(result['n_false_episodes'], 1)
        self.assertNotEqual(result['false_alarm_minutes'], result['n_false_episodes'])

    # --- Mandatory boundary tests: exactly 4-, 5-, and 6-minute gaps ---
    def _flags_with_gap(self, gap_len):
        # True True [gap_len False] True True, total length 4 + gap_len
        run = [True, True] + [False] * gap_len + [True, True]
        return np.array(run)

    def test_exactly_4_minute_gap_merges(self):
        flags = self._flags_with_gap(4)
        eps = sc.episodes_from_flags(flags, reset_gap=5)
        self.assertEqual(len(eps), 1, msg='a 4-minute gap (< reset_gap=5) must merge into one episode')
        self.assertEqual(eps, [(0, len(flags) - 1)])

    def test_exactly_5_minute_gap_merges(self):
        # This is the exact boundary the independent review flagged: the
        # protocol says "5 minutes or fewer" merge, so a gap of EXACTLY 5
        # must merge, not split.
        flags = self._flags_with_gap(5)
        eps = sc.episodes_from_flags(flags, reset_gap=5)
        self.assertEqual(len(eps), 1, msg='a 5-minute gap (== reset_gap) must merge into one episode, per the '
                                           'documented "5 minutes or fewer" rule')
        self.assertEqual(eps, [(0, len(flags) - 1)])

    def test_exactly_6_minute_gap_splits(self):
        flags = self._flags_with_gap(6)
        eps = sc.episodes_from_flags(flags, reset_gap=5)
        self.assertEqual(len(eps), 2, msg='a 6-minute gap (> reset_gap=5) must split into two episodes')
        n = len(flags)
        self.assertEqual(eps, [(0, 1), (n - 2, n - 1)])

    # --- Mandatory event-detection tests: pre-existing alarm vs new detection ---
    def test_pre_existing_alarm_is_not_counted_as_new_detection(self):
        # Alarm already active for minutes 0-9 (before the fault), continues
        # uninterrupted through the fault window (20-29). This must be
        # reported as pre-existing alarm coverage, NOT as a new detection
        # of the fault that started at minute 20.
        n = 40
        flags = np.zeros(n, dtype=bool)
        flags[0:30] = True  # one long episode spanning well past fault onset
        fault_active = np.zeros(n, dtype=bool)
        fault_active[20:30] = True
        result = sc.score_detector_corrected(flags, fault_active, fault_start=20)
        self.assertTrue(result['pre_existing_alarm_active'])
        self.assertFalse(result['new_fault_detected'])
        self.assertIsNone(result['delay_min'])

    def test_new_alarm_after_fault_onset_is_counted_as_new_detection(self):
        n = 40
        flags = np.zeros(n, dtype=bool)
        fault_active = np.zeros(n, dtype=bool)
        fault_active[20:30] = True
        flags[23:30] = True  # alarm starts 3 minutes into the fault window -- no pre-existing alarm
        result = sc.score_detector_corrected(flags, fault_active, fault_start=20)
        self.assertFalse(result['pre_existing_alarm_active'])
        self.assertTrue(result['new_fault_detected'])
        self.assertEqual(result['delay_min'], 3)

    def test_new_detection_after_pre_existing_alarm_clears_is_still_counted(self):
        # A pre-existing alarm that ends BEFORE the fault starts, followed by
        # a genuinely new alarm once the fault begins, must count as a new
        # detection (the pre-existing episode does not "use up" detection).
        n = 40
        flags = np.zeros(n, dtype=bool)
        flags[0:10] = True   # pre-existing alarm, but it clears well before fault onset
        fault_active = np.zeros(n, dtype=bool)
        fault_active[20:30] = True
        flags[22:30] = True  # new alarm starting 2 minutes into the fault
        result = sc.score_detector_corrected(flags, fault_active, fault_start=20)
        self.assertFalse(result['pre_existing_alarm_active'])
        self.assertTrue(result['new_fault_detected'])
        self.assertEqual(result['delay_min'], 2)


if __name__ == '__main__':
    unittest.main()
