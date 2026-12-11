"""Publish fake sensor messages, to test the fog node without hardware.

Examples:
    python sim_publish.py slot 1 empty
    python sim_publish.py slot 1 occupied
    python sim_publish.py exit TOOL-01 -55
"""
import argparse
import json
import time

import paho.mqtt.publish as publish

parser = argparse.ArgumentParser()
parser.add_argument("--broker", default="localhost")
sub = parser.add_subparsers(dest="kind", required=True)
p_slot = sub.add_parser("slot")
p_slot.add_argument("slot", type=int)
p_slot.add_argument("state", choices=["empty", "occupied"])
p_exit = sub.add_parser("exit")
p_exit.add_argument("tag")
p_exit.add_argument("rssi", type=int)
args = parser.parse_args()

if args.kind == "slot":
    topic = f"workshop/shelf/slot/{args.slot}"
    payload = {"slot": args.slot, "state": args.state, "ts": time.time()}
    retain = True
else:
    topic = "workshop/exit/tag"
    payload = {"tag": args.tag, "rssi": args.rssi}
    retain = False

publish.single(topic, json.dumps(payload), qos=1, retain=retain, hostname=args.broker)
print("Published", topic, payload)
