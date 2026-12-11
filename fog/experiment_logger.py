"""Log test actions and MQTT messages to a CSV file, to measure detection rate and delay.

Run it on a laptop or the fog node. Press Enter at the moment you do
something (place/remove an item, carry a tag out). Type a short note first
if you like, e.g. "remove 1". Every MQTT message is logged with the time it
arrived, on the same clock, so delay = message time - action time.

    python experiment_logger.py --broker 192.168.0.10 --out rq1_slot1.csv
"""
import argparse
import csv
import time

import paho.mqtt.client as mqtt

parser = argparse.ArgumentParser()
parser.add_argument("--broker", default="localhost")
parser.add_argument("--out", default="experiment.csv")
args = parser.parse_args()

out = open(args.out, "a", newline="")
writer = csv.writer(out)
writer.writerow(["time", "kind", "topic_or_note", "payload"])


def on_connect(client, userdata, flags, reason_code, properties):
    client.subscribe("workshop/#")


def on_message(client, userdata, msg):
    writer.writerow([f"{time.time():.3f}", "mqtt", msg.topic, msg.payload.decode()])
    out.flush()
    print("MQTT", msg.topic, msg.payload.decode())


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_message = on_message
client.connect(args.broker, 1883)
client.loop_start()

print("Press Enter at each action (Ctrl+C to stop).")
try:
    while True:
        note = input()
        writer.writerow([f"{time.time():.3f}", "action", note, ""])
        out.flush()
        print("Action logged:", note or "(no note)")
except (KeyboardInterrupt, EOFError):
    pass
finally:
    client.loop_stop()
    out.close()
