"""Shelf edge node: finds the ArUco marker in each slot and publishes slot states over MQTT.

A marker is glued to the floor of each slot. An item in the slot covers its
marker, so: marker visible = slot empty, marker hidden = slot occupied.

    python shelf_node.py              # run
    python shelf_node.py --snapshot   # save snapshot.jpg with the found markers, then exit
"""
import argparse
import json
import time

import cv2
import paho.mqtt.client as mqtt
from picamera2 import Picamera2

BROKER = "10.42.0.204"
# BROKER = "192.168.0.10"        # TODO: IP address of the fog node
PORT = 1883
NODE_ID = "shelf-node-1"
TOPIC = "workshop/shelf/slot/{}"
SLOT_MARKERS = {1: 1, 2: 2, 3: 3}  # slot number -> ArUco marker id in that slot
STABLE_FRAMES = 5              # frames in a row that must agree before a slot changes state
FRAME_DELAY = 0.1              # seconds between frames


def make_detector():
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    if hasattr(cv2.aruco, "ArucoDetector"):  # OpenCV 4.7 and later
        detector = cv2.aruco.ArucoDetector(dictionary, cv2.aruco.DetectorParameters())
        return lambda gray: detector.detectMarkers(gray)[:2]
    params = cv2.aruco.DetectorParameters_create()  # OpenCV 4.6 and earlier
    return lambda gray: cv2.aruco.detectMarkers(gray, dictionary, parameters=params)[:2]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", action="store_true")
    args = parser.parse_args()

    cam = Picamera2()
    cam.configure(cam.create_preview_configuration(main={"size": (1280, 720), "format": "RGB888"}))
    cam.start()
    time.sleep(1)  # let exposure settle
    detect = make_detector()

    if args.snapshot:
        frame = cam.capture_array()
        corners, ids = detect(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
        cv2.aruco.drawDetectedMarkers(frame, corners, ids)
        cv2.imwrite("snapshot.jpg", frame)
        print("Markers found:", [] if ids is None else sorted(int(i) for i in ids.flatten()))
        return

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=NODE_ID)
    client.will_set(f"workshop/status/{NODE_ID}", "offline", qos=1, retain=True)
    client.connect(BROKER, PORT)
    client.loop_start()
    client.publish(f"workshop/status/{NODE_ID}", "online", qos=1, retain=True)

    state = {slot: None for slot in SLOT_MARKERS}  # last published state
    streak = {slot: 0 for slot in SLOT_MARKERS}    # frames in a row that disagree with it
    print("Shelf node running. Press Ctrl+C to stop.")
    while True:
        _, ids = detect(cv2.cvtColor(cam.capture_array(), cv2.COLOR_BGR2GRAY))
        seen = set() if ids is None else {int(i) for i in ids.flatten()}
        for slot, marker in SLOT_MARKERS.items():
            observed = "empty" if marker in seen else "occupied"
            if observed == state[slot]:
                streak[slot] = 0
                continue
            streak[slot] += 1
            if streak[slot] >= STABLE_FRAMES:
                state[slot] = observed
                streak[slot] = 0
                msg = {"slot": slot, "state": observed, "ts": time.time()}
                client.publish(TOPIC.format(slot), json.dumps(msg), qos=1, retain=True)
                print("Published", msg)
        time.sleep(FRAME_DELAY)


if __name__ == "__main__":
    main()
