"""Replay a scenario CSV as MQTT messages, in the format of docs/mqtt_topics.md.

Usage:
    python replay.py scenarios/taken_without_checkout.csv
    python replay.py scenarios/wrong_slot.csv --broker 192.168.4.1 --speed 5
    python replay.py scenarios/normal_loan_return.csv --dry-run

Scenario rows (offset_s = seconds from scenario start):
    offset_s,event,arg1,arg2
    0,checkout,U01,T03        register a loan (user, item)
    3,slot,S3,empty           camera reports slot state (slot, empty|occupied)
    20,return,U01,T03         register a return (user, item)
    5,exit,B01,-48            exit scanner sees tag (tag, peak RSSI)
Lines starting with # are comments.
"""

import argparse
import csv
import json
import time
from pathlib import Path

DEVICE_ID = "sim-01"
PREFIX = "toollib"
DEFAULT_LOAN_DAYS = 7


def now_ms() -> int:
    return int(time.time() * 1000)


def read_scenario(path: Path) -> list[dict]:
    rows = []
    with path.open(newline="", encoding="utf-8") as f:
        lines = (line for line in f if line.strip() and not line.lstrip().startswith("#"))
        for row in csv.DictReader(lines):
            row = {k.strip(): (v or "").strip() for k, v in row.items()}
            row["offset_s"] = float(row["offset_s"])
            rows.append(row)
    return sorted(rows, key=lambda r: r["offset_s"])


def build_message(row: dict, seq: int) -> tuple[str, dict, bool]:
    """Return (topic, payload, retain) for one scenario row."""
    ts = now_ms()
    base = {"device_id": DEVICE_ID, "seq": seq, "ts_ms": ts}
    event, a1, a2 = row["event"], row.get("arg1", ""), row.get("arg2", "")

    if event == "slot":
        if a2 not in ("empty", "occupied"):
            raise ValueError(f"slot state must be empty or occupied, got {a2!r}")
        payload = {**base, "slot_id": a1, "source": "camera", "state": a2,
                   "debounce_n": 0, "first_change_ts_ms": ts}
        return f"{PREFIX}/shelf/{a1}/state", payload, True

    if event in ("checkout", "return"):
        payload = {**base, "action": event, "user_id": a1, "item_id": a2}
        if event == "checkout":
            payload["due_ts_ms"] = ts + DEFAULT_LOAN_DAYS * 24 * 3600 * 1000
        return f"{PREFIX}/loans/cmd", payload, False

    if event == "exit":
        payload = {**base, "tag_id": a1, "rssi_peak": int(a2 or -50),
                   "rssi_threshold": -60, "above_threshold_ms": 1000, "rule": "sim"}
        return f"{PREFIX}/exit/{DEVICE_ID}/event", payload, False

    raise ValueError(f"unknown event {event!r}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenario", type=Path)
    ap.add_argument("--broker", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--speed", type=float, default=1.0, help="2 = twice as fast")
    ap.add_argument("--dry-run", action="store_true", help="print messages instead of publishing")
    args = ap.parse_args()

    rows = read_scenario(args.scenario)
    status_topic = f"{PREFIX}/device/{DEVICE_ID}/status"

    client = None
    if not args.dry_run:
        import paho.mqtt.client as mqtt  # paho-mqtt 2.x

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=DEVICE_ID)
        will = {"device_id": DEVICE_ID, "ts_ms": now_ms(), "status": "offline"}
        client.will_set(status_topic, json.dumps(will), qos=1, retain=True)
        client.connect(args.broker, args.port, keepalive=30)
        client.loop_start()
        online = {"device_id": DEVICE_ID, "ts_ms": now_ms(), "status": "online"}
        client.publish(status_topic, json.dumps(online), qos=1, retain=True).wait_for_publish()

    start = time.monotonic()
    try:
        for seq, row in enumerate(rows):
            wait = start + row["offset_s"] / args.speed - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            topic, payload, retain = build_message(row, seq)
            text = json.dumps(payload)
            print(f"[{row['offset_s']:>6.1f}s] {topic}{' (retained)' if retain else ''} {text}")
            if client:
                client.publish(topic, text, qos=1, retain=retain).wait_for_publish()
    finally:
        if client:
            offline = {"device_id": DEVICE_ID, "ts_ms": now_ms(), "status": "offline"}
            client.publish(status_topic, json.dumps(offline), qos=1, retain=True).wait_for_publish()
            client.loop_stop()
            client.disconnect()


if __name__ == "__main__":
    main()
