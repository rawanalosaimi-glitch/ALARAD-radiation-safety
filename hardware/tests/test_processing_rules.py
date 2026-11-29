"""
Phase 1 — Software Foundation offline tests.

Runs with zero external dependencies for the core rule tests; the schema
validation test uses `jsonschema` if installed and is skipped (not failed)
otherwise, so this suite works in a bare Python 3.10+ environment.

Run with:  python3 -m unittest discover -s hardware/tests -v
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server_rules"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "emulator"))

from processing_rules import (  # noqa: E402
    is_delayed,
    classify_sequence,
    classify_duplicate,
    is_frozen,
    should_count_toward_official_dose,
)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema" / "alarad-reading.schema.json"

try:
    import jsonschema  # noqa: E402
    HAVE_JSONSCHEMA = True
except ImportError:
    HAVE_JSONSCHEMA = False


def sample_payload(**overrides):
    base = {
        "schema_version": "1.1",
        "device_id": "ALARAD-DSM-9001",
        "employee_id": "ST-04",
        "facility_id": "HOSP-A",
        "shift": "Day — 07:00-15:00",
        "sequence_number": 10,
        "timestamp_utc": "2026-11-29T07:14:32Z",
        "device_timestamp_utc": "2026-11-29T07:14:30Z",
        "data_source": "real",
        "readings": {
            "dose_rate_uSv_h": 201.0,
            "cumulative_dose_mSv": 0.14,
            "raw_counts": None,
            "heart_rate_bpm": None,
            "respiratory_rate_bpm": None,
            "location": None,
        },
        "sensor_status": {
            "calibration_status": "calibrated",
            "calibration_due_date": "2027-05-01",
            "fault_code": None,
        },
        "device_status": {
            "battery_pct": 74,
            "firmware_version": "1.3.2",
            "signal_quality": "good",
            "connectivity_state": "online",
        },
    }
    base.update(overrides)
    return base


class TestDelayedDetection(unittest.TestCase):
    def test_on_time_reading_is_not_delayed(self):
        p = sample_payload(timestamp_utc="2026-11-29T07:14:32Z", device_timestamp_utc="2026-11-29T07:14:30Z")
        self.assertFalse(is_delayed(p))

    def test_stale_device_timestamp_is_delayed(self):
        p = sample_payload(timestamp_utc="2026-11-29T07:16:32Z", device_timestamp_utc="2026-11-29T07:14:30Z")
        self.assertTrue(is_delayed(p))

    def test_exactly_at_threshold_is_not_yet_delayed(self):
        p = sample_payload(timestamp_utc="2026-11-29T07:15:30Z", device_timestamp_utc="2026-11-29T07:14:30Z")
        self.assertFalse(is_delayed(p))  # 60s exactly — strictly-greater-than rule


class TestSequenceAndDuplicates(unittest.TestCase):
    def test_first_reading_ever_is_ok(self):
        self.assertEqual(classify_sequence(None, 1), "ok")

    def test_strictly_increasing_is_ok(self):
        self.assertEqual(classify_sequence(10, 11), "ok")

    def test_exact_repeat_is_duplicate_candidate(self):
        self.assertEqual(classify_sequence(10, 10), "exact_duplicate_candidate")

    def test_small_backward_jump_is_replay_rejected(self):
        self.assertEqual(classify_sequence(10, 8), "replay_rejected")

    def test_large_backward_jump_is_reboot_not_rejected(self):
        # device restarted and its persisted counter was lost/reset
        self.assertEqual(classify_sequence(5000, 1), "reboot_detected")

    def test_true_duplicate_payload_is_ignored_not_rejected(self):
        p1 = sample_payload()
        p2 = sample_payload()  # identical except we'll vary only timestamp_utc, which is excluded from comparison
        p2["timestamp_utc"] = "2026-11-29T07:14:40Z"
        self.assertEqual(classify_duplicate(p1, p2), "true_duplicate")

    def test_same_sequence_different_content_is_integrity_conflict(self):
        p1 = sample_payload()
        p2 = sample_payload(readings={**p1["readings"], "dose_rate_uSv_h": 999.0})
        self.assertEqual(classify_duplicate(p1, p2), "integrity_conflict")


class TestFrozenDetection(unittest.TestCase):
    def test_five_identical_readings_is_frozen(self):
        self.assertTrue(is_frozen([180.0, 180.0, 180.0, 180.0, 180.0]))

    def test_four_identical_is_not_yet_frozen(self):
        self.assertFalse(is_frozen([180.0, 180.0, 180.0, 180.0]))

    def test_varying_readings_is_not_frozen(self):
        self.assertFalse(is_frozen([180.0, 181.0, 179.5, 180.2, 180.0]))


class TestOfficialDoseInclusion(unittest.TestCase):
    def test_real_clean_reading_counts(self):
        self.assertTrue(should_count_toward_official_dose(sample_payload(data_source="real")))

    def test_simulated_reading_never_counts(self):
        self.assertFalse(should_count_toward_official_dose(sample_payload(data_source="simulated")))

    def test_faulted_real_reading_does_not_count(self):
        p = sample_payload(sensor_status={"calibration_status": "calibrated", "calibration_due_date": None, "fault_code": "delayed"})
        self.assertFalse(should_count_toward_official_dose(p))


@unittest.skipUnless(HAVE_JSONSCHEMA, "jsonschema package not installed in this environment")
class TestFormalSchema(unittest.TestCase):
    def setUp(self):
        self.schema = json.loads(SCHEMA_PATH.read_text())
        self.validator = jsonschema.Draft202012Validator(self.schema)

    def test_valid_real_payload_passes(self):
        errors = list(self.validator.iter_errors(sample_payload()))
        self.assertEqual(errors, [])

    def test_real_payload_with_null_dose_rate_fails(self):
        p = sample_payload()
        p["readings"]["dose_rate_uSv_h"] = None
        errors = list(self.validator.iter_errors(p))
        self.assertTrue(errors, "a real-mode payload with a null dose_rate_uSv_h must fail schema validation")

    def test_simulated_payload_with_null_vitals_passes(self):
        p = sample_payload(data_source="simulated")
        p["readings"]["heart_rate_bpm"] = None
        p["readings"]["respiratory_rate_bpm"] = None
        p["readings"]["location"] = None
        errors = list(self.validator.iter_errors(p))
        self.assertEqual(errors, [])

    def test_unknown_extra_field_is_rejected(self):
        p = sample_payload()
        p["unexpected_field"] = "should not be allowed"
        errors = list(self.validator.iter_errors(p))
        self.assertTrue(errors)

    def test_bad_device_id_pattern_is_rejected(self):
        p = sample_payload(device_id="not-a-valid-id")
        errors = list(self.validator.iter_errors(p))
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
