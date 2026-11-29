#!/usr/bin/env python3
"""
ALARAD Virtual Hardware Emulator — alert-listener companion (Phase 3).

Polls GET /v1/devices/{deviceId}/alerts, and for every pending alert it
finds: immediately sends the device's own delivery ack (POST .../ack —
"I received this and vibrated"), then, after a short simulated reaction
delay, sends the SEPARATE employee acknowledgement (POST
.../employee-ack — "the human actually pressed acknowledge"). These are
never the same event; see Phase 3 doc "§11" and
hardware/backend/app/routers/alerts.py.

This is the piece of the acceptance chain that makes
"Dashboard -> Alert -> Virtual Hardware Emulator -> Acknowledgment"
actually happen end to end, rather than only the reading-ingestion
direction the main emulator script already covered.

Usage:
  python3 alert_listener.py --base-url http://127.0.0.1:8000 \
      --device-id ALARAD-DSM-9001 --secret <hmac secret from /bind> \
      --poll-interval 2 --employee-ack-delay 3 --max-cycles 10
"""
import argparse
import hashlib
import hmac
import json
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sign(secret, body_bytes):
    return hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()


def call(method, url, secret, body_dict):
    body = json.dumps(body_dict).encode("utf-8")
    sig = sign(secret, body)
    req = urllib.request.Request(url, data=body if method != "GET" else body,
                                  headers={"Content-Type": "application/json", "X-Device-Signature": sig},
                                  method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--secret", required=True, help="HMAC secret from this device's /bind response")
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument("--employee-ack-delay", type=float, default=2.0,
                         help="Seconds to wait after delivery-ack before sending the SEPARATE employee-ack, to make the two events visibly distinct in logs/screenshots.")
    parser.add_argument("--max-cycles", type=int, default=0, help="0 = run forever")
    args = parser.parse_args()

    cycle = 0
    print(f"[alert-listener] polling {args.base_url} for device {args.device_id} every {args.poll_interval}s", file=sys.stderr)
    while True:
        cycle += 1
        status, alerts = call("GET", f"{args.base_url}/v1/devices/{args.device_id}/alerts", args.secret, {})
        if status == 200 and alerts:
            for alert in alerts:
                print(f"[alert-listener] *** VIBRATING *** received alert {alert['alert_id']} "
                      f"level={alert['level']} message={alert['message_short']!r}", file=sys.stderr)
                ack_status, _ = call("POST", f"{args.base_url}/v1/devices/{args.device_id}/alerts/{alert['alert_id']}/ack",
                                      args.secret, {"ack_timestamp_utc": now_iso()})
                print(f"[alert-listener] delivery ack -> HTTP {ack_status}", file=sys.stderr)

                time.sleep(args.employee_ack_delay)
                emp_status, _ = call("POST", f"{args.base_url}/v1/devices/{args.device_id}/alerts/{alert['alert_id']}/employee-ack",
                                      args.secret, {"ack_timestamp_utc": now_iso()})
                print(f"[alert-listener] employee ack (separate event, after simulated reaction delay) -> HTTP {emp_status}", file=sys.stderr)
        elif status != 200:
            print(f"[alert-listener] poll failed: HTTP {status} {alerts}", file=sys.stderr)

        if args.max_cycles and cycle >= args.max_cycles:
            break
        time.sleep(args.poll_interval)


if __name__ == "__main__":
    main()
