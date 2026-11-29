"""
Phase 2.1 §7 — concurrency, tested with real threads against the real
local Postgres test database (the row-level lock in readings.py is
actually exercised, not just read as code).

Design note from actually running this: an earlier version of this file
tried sending 10 DIFFERENT sequence numbers from the SAME device fully
concurrently and asserted they'd all be accepted. That is not a realistic
scenario for one physical watch on one connection (it sends one reading at
a time, strictly in order) — running it for real showed the row lock
correctly serializes the racing requests, and whichever arrives at the
lock "out of order" relative to the others is correctly treated as a
replay/stale sequence number, exactly as it should be if this really were
two attackers racing a single device's identity. The two tests below are
the realistic concurrency scenarios instead: many DIFFERENT devices at
once (normal, expected), and the SAME exact reading retried concurrently
(a network-retry duplicate, which must land as exactly one row either way).
"""
from concurrent.futures import ThreadPoolExecutor
from helpers import bind_device, make_reading, post_reading


def test_many_different_devices_sending_concurrently_do_not_interfere(client, admin_token):
    device_ids = [f"ALARAD-DSM-410{i}" for i in range(8)]
    secrets = {d: bind_device(client, admin_token, d, employee_id=f"ST-{d[-2:]}", device_class="real") for d in device_ids}

    def send(device_id):
        payload = make_reading(device_id, f"ST-{device_id[-2:]}", "HOSP-A", "Day", 1,
                                data_source="real", dose_rate=200.0)
        return device_id, post_reading(client, "HOSP-A", secrets[device_id], payload)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(send, device_ids))

    for device_id, resp in results:
        assert resp.status_code == 202, (device_id, resp.text)
        assert resp.json()["counted_toward_official_dose"] is True

    for device_id in device_ids:
        view = client.get("/v1/facilities/HOSP-A/readings", params={"deviceId": device_id, "dataSource": "real"})
        assert len(view.json()["items"]) == 1


def test_concurrent_exact_duplicates_result_in_exactly_one_stored_row(client, admin_token):
    """The real race this test exists for: several threads all retry the
    SAME byte-identical reading for one device at once (e.g. a flaky
    network layer retrying a request it never saw the response for). The
    row lock must serialize them so only one lands as the normal accept and
    every other identical resend — whenever it actually runs — is
    recognized as a true duplicate, never stored as a second row, and never
    crashes with a conflict error."""
    secret = bind_device(client, admin_token, "ALARAD-DSM-4002")
    payload = make_reading("ALARAD-DSM-4002", "ST-01", "HOSP-A", "Day", 1)

    def send(_):
        return post_reading(client, "HOSP-A", secret, payload)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(send, range(8)))

    assert all(r.status_code == 202 for r in results), [r.text for r in results]

    view = client.get("/v1/facilities/HOSP-A/readings", params={"deviceId": "ALARAD-DSM-4002", "dataSource": "simulated"})
    items = view.json()["items"]
    assert len(items) == 1  # exactly one row, no matter how many identical concurrent sends raced each other
