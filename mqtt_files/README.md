# Simulator

Replays a scenario file as MQTT messages in the format of `docs/mqtt_topics.md`, so the fog and web code can be developed without the hardware.

```
pip install -r requirements.txt
python replay.py scenarios/wrong_slot.csv                 # broker on localhost
python replay.py scenarios/wrong_slot.csv --broker <fog-pi-ip> --speed 5
python replay.py scenarios/wrong_slot.csv --dry-run       # print only, no broker needed
```

Each scenario file has a comment saying which alerts it should trigger. For quick manual tests, MQTT Explorer (Windows/macOS/Linux) can publish single messages by hand.

Message `device_id` is `sim-01`, so simulated events are easy to tell apart from real ones in the database.
