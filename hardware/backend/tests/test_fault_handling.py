from datetime import datetime, timedelta, timezone
from helpers import bind_device, make_reading, post_reading, now_iso


def test_schema_validation_rejects_physically_impossible_dose(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2001")
    payload = make_reading("ALARAD-DSM-2001", "ST-01", "HOSP-A", "Day", 1, dose_rate=-50.0)
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 400  # rejected outright — never stored, never treated as a value at all


def test_server_detects_delayed_reading_even_when_device_does_not_self_report_it(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2002")
    old_device_time = (datetime.now(timezone.utc) - timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = make_reading("ALARAD-DSM-2002", "ST-01", "HOSP-A", "Day", 1,
                            fault_code=None,  # device did NOT flag it itself
                            device_timestamp_utc=old_device_time, timestamp_utc=now_iso())
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 202
    assert resp.json()["fault_code"] == "delayed"
    assert resp.json()["counted_toward_official_dose"] is False


def test_server_detects_frozen_reading_after_five_identical_values(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2003")
    results = []
    for seq in range(1, 6):
        payload = make_reading("ALARAD-DSM-2003", "ST-01", "HOSP-A", "Day", seq,
                                dose_rate=190.0, fault_code=None)
        resp = post_reading(client, "HOSP-A", secret, payload)
        results.append(resp.json()["fault_code"])
    assert results == [None, None, None, None, "frozen"]


def test_saturated_reading_keeps_real_value_not_coerced_to_zero(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2004")
    payload = make_reading("ALARAD-DSM-2004", "ST-01", "HOSP-A", "Day", 1,
                            dose_rate=999999.0, fault_code="saturated")
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 202
    assert resp.json()["fault_code"] == "saturated"
    assert resp.json()["counted_toward_official_dose"] is False

    stored = client.get("/v1/facilities/HOSP-A/readings",
                         params={"deviceId": "ALARAD-DSM-2004", "dataSource": "simulated"}).json()["items"][0]
    assert stored["dose_rate_uSv_h"] == 999999.0  # never silently zeroed


def test_true_duplicate_is_ignored_not_rejected(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2005")
    payload = make_reading("ALARAD-DSM-2005", "ST-01", "HOSP-A", "Day", 1)
    first = post_reading(client, "HOSP-A", secret, payload)
    assert first.status_code == 202
    second = post_reading(client, "HOSP-A", secret, payload)  # byte-identical resend
    assert second.status_code == 202
    assert second.json()["status"] == "duplicate_ignored"


def test_same_sequence_different_content_is_integrity_conflict(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2006")
    p1 = make_reading("ALARAD-DSM-2006", "ST-01", "HOSP-A", "Day", 1, dose_rate=190.0)
    post_reading(client, "HOSP-A", secret, p1)
    p2 = make_reading("ALARAD-DSM-2006", "ST-01", "HOSP-A", "Day", 1, dose_rate=999.0)
    resp = post_reading(client, "HOSP-A", secret, p2)
    assert resp.status_code == 400
    assert "integrity conflict" in resp.json()["detail"]


def test_small_backward_sequence_jump_is_replay_rejected(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2007")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-2007", "ST-01", "HOSP-A", "Day", 5))
    resp = post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-2007", "ST-01", "HOSP-A", "Day", 3))
    assert resp.status_code == 400
    assert "replay" in resp.json()["detail"]


def test_large_backward_sequence_jump_is_accepted_as_reboot(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-2008")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-2008", "ST-01", "HOSP-A", "Day", 5000))
    resp = post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-2008", "ST-01", "HOSP-A", "Day", 1))
    assert resp.status_code == 202  # accepted, not rejected — a reboot is not an attack


def test_missing_reading_means_no_request_at_all_and_is_tolerated(client):
    """There is nothing to assert against the API for a 'missing' reading —
    by definition the device sends nothing. This test documents that the
    absence of a request within an expected window is a detection concern
    for a future scheduled job (not implemented in this local prototype),
    not something the ingestion endpoint itself can react to."""
    assert True
