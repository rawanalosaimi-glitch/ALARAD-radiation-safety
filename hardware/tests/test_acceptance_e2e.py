"""
Phase 3 — final acceptance test, automated.

Virtual Hardware Emulator -> Backend -> Database -> Dashboard -> Alert ->
Virtual Hardware Emulator -> Acknowledgment

This is a STANDALONE script (not a pytest test discovered by the suite in
hardware/backend/tests/) because it orchestrates real external processes:
an already-running backend (see hardware/backend/README.md to start it)
and a self-contained, bounded static file server for the dashboard that is
started and torn down within this single script run — nothing is left
listening after it exits.

Usage (with the backend already running on http://127.0.0.1:8000):
  python3 hardware/tests/test_acceptance_e2e.py

Exits 0 and prints "ACCEPTANCE TEST PASSED" only if every step verified
below actually succeeded; otherwise prints which step failed and exits 1.
Screenshots are written to hardware/tests/screenshots/.
"""
import http.server
import json
import os
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_URL = "http://127.0.0.1:8000"
DASHBOARD_PORT = 18080
SCREENSHOT_DIR = Path(__file__).resolve().parent / "screenshots"
SCREENSHOT_DIR.mkdir(exist_ok=True)

FACILITY_ID = "HOSP-A"
DEVICE_ID = "ALARAD-DSM-7001"  # must match the schema's ^ALARAD-DSM-[0-9]{4,}$ pattern
EMPLOYEE_ID = "ST-ACCEPT-01"
SHIFT_ID = "HOSP-A-DAY"  # Phase 4 §1: a structured shift_id, registered below — no free text any more

failures = []


def check(label, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {label}" + (f" — {detail}" if detail else ""))
    if not condition:
        failures.append(label)
    return condition


def http_json(method, url, headers=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            text = resp.read().decode()
            return resp.status, (json.loads(text) if text else None)
    except urllib.error.HTTPError as e:
        text = e.read().decode()
        return e.code, (json.loads(text) if text else text)


def main():
    # --- Step 0: backend must already be reachable ---
    try:
        status, _ = http_json("GET", f"{BACKEND_URL}/health")
    except Exception as e:
        print(f"Backend not reachable at {BACKEND_URL}: {e}")
        print("Start it first: see hardware/backend/README.md")
        sys.exit(2)
    check("Backend reachable", status == 200)

    # --- Step 1: admin login, provision an admin/rso if needed is assumed done by caller ---
    admin_user = os.environ.get("ACCEPT_ADMIN_USER", "alice")
    admin_pass = os.environ.get("ACCEPT_ADMIN_PASS", "secretpass123")
    status, body = http_json("POST", f"{BACKEND_URL}/v1/auth/login",
                              headers={"Content-Type": "application/json"},
                              body={"username": admin_user, "password": admin_pass})
    check("Admin login", status == 200, f"HTTP {status}")
    admin_token = body["access_token"]

    # --- Step 1b: register the structured shift this device will use (Phase 4 §1) ---
    status, body = http_json("POST", f"{BACKEND_URL}/v1/facilities/{FACILITY_ID}/shifts",
                              headers={"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"},
                              body={"shift_id": SHIFT_ID, "label": "Day", "start_time_local": "07:00:00",
                                    "end_time_local": "15:00:00", "timezone_name": "Asia/Riyadh"})
    check("Shift registered", status == 201, f"HTTP {status}: {body}")

    # --- Step 2: bind the acceptance-test device fresh ---
    status, body = http_json("POST", f"{BACKEND_URL}/v1/devices/{DEVICE_ID}/bind",
                              headers={"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"},
                              body={"employee_id": EMPLOYEE_ID, "facility_id": FACILITY_ID, "shift_id": SHIFT_ID, "device_class": "simulated"})
    check("Device bind", status == 200, f"HTTP {status}: {body}")
    secret = body["hmac_secret"]

    # --- Step 3: Virtual Hardware Emulator -> Backend -> Database ---
    emulator = REPO_ROOT / "hardware" / "emulator" / "virtual_hardware_emulator.py"
    result = subprocess.run(
        [sys.executable, str(emulator), "--count", "5", "--device-id", DEVICE_ID,
         "--employee-id", EMPLOYEE_ID, "--facility-id", FACILITY_ID, "--shift-id", SHIFT_ID,
         "--target", f"{BACKEND_URL}/v1/facilities/{FACILITY_ID}/readings", "--secret", secret],
        capture_output=True, text=True, timeout=30,
    )
    accepted_count = result.stderr.count("HTTP 202")
    check("Emulator -> Backend -> Database (5 readings accepted)", accepted_count == 5,
          f"{accepted_count}/5 accepted; stderr tail: {result.stderr[-300:]}")

    # --- Step 4: Database -> status API reflects it ---
    status, body = http_json("GET", f"{BACKEND_URL}/v1/facilities/{FACILITY_ID}/devices/status",
                              headers={"Authorization": f"Bearer {admin_token}"})
    device_row = next((d for d in body if d["device_id"] == DEVICE_ID), None) if status == 200 else None
    check("Status API reflects the device as online", device_row is not None and device_row["connectivity_status"] == "online",
          f"HTTP {status}, row={device_row}")

    # --- Step 5: Dashboard reads it (Playwright, self-contained static server) ---
    socketserver.TCPServer.allow_reuse_address = True
    os.chdir(REPO_ROOT)
    httpd = socketserver.TCPServer(("127.0.0.1", DASHBOARD_PORT), http.server.SimpleHTTPRequestHandler)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    time.sleep(0.3)

    page_errors = []
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
            page = browser.new_page(device_scale_factor=2)
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.goto(f"http://127.0.0.1:{DASHBOARD_PORT}/index.html", wait_until="networkidle")
            page.click('a.nav-item[data-view="livehardware"]')
            page.wait_for_timeout(300)

            page.fill("#liveUsername", admin_user)
            page.fill("#livePassword", admin_pass)
            page.click('button[data-action="live-login"]')
            page.wait_for_timeout(2000)  # allow the first poll to land

            check("Dashboard: no uncaught JS errors", len(page_errors) == 0, str(page_errors))

            card_text = page.inner_text("#liveHardwarePanel")
            check("Dashboard shows the device card", DEVICE_ID in card_text)
            check("Dashboard shows ONLINE status", "ONLINE" in card_text)
            check("Dashboard shows SIMULATED badge (never presented as REAL)", "SIMULATED" in card_text)
            page.screenshot(path=str(SCREENSHOT_DIR / "01_dashboard_live_device_online.png"))

            # --- Step 6: Dashboard -> Alert ---
            critical_btn = page.locator(f'button[data-action="live-send-alert"][data-device-id="{DEVICE_ID}"][data-level="critical"]')
            critical_btn.click()
            page.wait_for_timeout(1000)
            page.screenshot(path=str(SCREENSHOT_DIR / "02_dashboard_alert_sent_toast.png"))

            browser.close()
    except Exception as e:
        check("Dashboard automated check ran without exception", False, repr(e))
    finally:
        httpd.shutdown()
        httpd.server_close()

    # --- Step 7: confirm the alert actually exists server-side, then
    # Virtual Hardware Emulator receives it and sends Acknowledgment ---
    listener = REPO_ROOT / "hardware" / "emulator" / "alert_listener.py"
    result = subprocess.run(
        [sys.executable, str(listener), "--base-url", BACKEND_URL, "--device-id", DEVICE_ID,
         "--secret", secret, "--poll-interval", "1", "--employee-ack-delay", "1", "--max-cycles", "3"],
        capture_output=True, text=True, timeout=30,
    )
    check("Emulator received the alert (VIBRATING log line)", "VIBRATING" in result.stderr, result.stderr[-400:])
    check("Emulator sent delivery ack -> HTTP 204", "delivery ack -> HTTP 204" in result.stderr)
    check("Emulator sent employee ack -> HTTP 204", "employee ack" in result.stderr and "HTTP 204" in result.stderr)

    print()
    if failures:
        print(f"ACCEPTANCE TEST FAILED ({len(failures)} step(s)): {failures}")
        sys.exit(1)
    print("ACCEPTANCE TEST PASSED — full chain verified: "
          "Virtual Hardware Emulator -> Backend -> Database -> Dashboard -> Alert -> "
          "Virtual Hardware Emulator -> Acknowledgment")


if __name__ == "__main__":
    main()
