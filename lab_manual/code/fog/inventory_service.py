"""Inventory service on the fog node.

Subscribes to slot and exit-scanner messages, stores them in SQLite,
compares them with the registered loans and publishes alerts.
"""
import json
import time

import paho.mqtt.client as mqtt

import db

BROKER = "localhost"   # Mosquitto runs on the same Pi
PORT = 1883
TAKEN_GRACE = 120      # s a slot may stay empty before a loan must exist
RETURN_GRACE = 180     # s after a registered return before the item must be back in its slot
EXIT_COOLDOWN = 60     # s between two exit alerts for the same item

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="inventory-service")


def raise_alert(conn, kind, item_id, slot, message, after=None):
    alert = db.add_alert(conn, kind, item_id, slot, message, after)
    if alert:
        print("ALERT", alert)
        client.publish("workshop/alerts", json.dumps(alert), qos=1)


def handle_slot(conn, data, now):
    slot, state = int(data["slot"]), data["state"]
    old = conn.execute("SELECT state FROM slots WHERE slot = ?", (slot,)).fetchone()
    if old is None or old["state"] == state:
        return  # unknown slot, or a repeat of a retained message
    conn.execute("UPDATE slots SET state = ?, since = ? WHERE slot = ?", (state, now, slot))
    item = conn.execute("SELECT * FROM items WHERE slot = ?", (slot,)).fetchone()
    # Rule 3: wrong slot. The slot is filled while its own item is still on loan.
    if item and state == "occupied" and db.active_loan(conn, item["id"]):
        raise_alert(conn, "wrong_slot", item["id"], slot,
                    f"Slot {slot} was filled while {item['name']} is still on loan")


def handle_exit(conn, data, now):
    item = conn.execute("SELECT * FROM items WHERE tag = ?", (data["tag"],)).fetchone()
    # Rule 1 (exit): a tagged item leaves the room without a loan.
    if item and not db.active_loan(conn, item["id"]):
        raise_alert(conn, "taken_without_checkout", item["id"], item["slot"],
                    f"{item['name']} was seen at the exit without a loan (RSSI {data.get('rssi')} dBm)",
                    after=now - EXIT_COOLDOWN)


def on_connect(client, userdata, flags, reason_code, properties):
    print("Connected to broker:", reason_code)
    client.subscribe([("workshop/shelf/slot/+", 1), ("workshop/exit/tag", 1)])


def on_message(client, userdata, msg):
    now = time.time()
    try:
        data = json.loads(msg.payload)
    except ValueError:
        print("Ignoring bad payload on", msg.topic, msg.payload)
        return
    conn = db.connect()
    with conn:
        conn.execute("INSERT INTO events (ts, topic, data) VALUES (?, ?, ?)",
                     (now, msg.topic, msg.payload.decode()))
        if msg.topic.startswith("workshop/shelf/slot/"):
            handle_slot(conn, data, now)
        elif msg.topic == "workshop/exit/tag":
            handle_exit(conn, data, now)
    conn.close()


def check_timers():
    now = time.time()
    conn = db.connect()
    with conn:
        # Rule 1 (shelf): the slot has been empty for a while and nobody borrowed
        # the item, or registered a return of it, since it disappeared.
        rows = conn.execute(
            "SELECT i.id, i.name, i.slot, s.since FROM items i JOIN slots s ON s.slot = i.slot "
            "WHERE s.state = 'empty' AND s.since < ?", (now - TAKEN_GRACE,)).fetchall()
        for row in rows:
            loan = conn.execute(
                "SELECT 1 FROM loans WHERE item_id = ? AND (returned_at IS NULL OR returned_at > ?)",
                (row["id"], row["since"])).fetchone()
            if not loan:
                raise_alert(conn, "taken_without_checkout", row["id"], row["slot"],
                            f"{row['name']} has been gone from slot {row['slot']} without a loan",
                            after=row["since"])

        # Rule 2: a return was registered, but the slot is still not occupied.
        rows = conn.execute(
            "SELECT l.id, l.item_id, i.name, i.slot, s.state FROM loans l "
            "JOIN items i ON i.id = l.item_id JOIN slots s ON s.slot = i.slot "
            "WHERE l.returned_at IS NOT NULL AND l.return_checked = 0 AND l.returned_at < ?",
            (now - RETURN_GRACE,)).fetchall()
        for row in rows:
            if row["state"] != "occupied":
                raise_alert(conn, "return_not_happened", row["item_id"], row["slot"],
                            f"Return of {row['name']} was registered, but slot {row['slot']} is still empty")
            conn.execute("UPDATE loans SET return_checked = 1 WHERE id = ?", (row["id"],))
    conn.close()


def main():
    db.init()
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(BROKER, PORT)
    client.loop_start()
    print("Inventory service running. Press Ctrl+C to stop.")
    try:
        while True:
            check_timers()
            time.sleep(1)
    except KeyboardInterrupt:
        client.loop_stop()


if __name__ == "__main__":
    main()
