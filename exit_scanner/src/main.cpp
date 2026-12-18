// Exit scanner: an ESP32 by the door scans for BLE item tags and publishes
// over MQTT when a tag's signal stays strong, i.e. the item is leaving.
// A door sensor (reed switch, or a jumper wire for testing) between GPIO 4
// and GND reports every time the door opens.
// Tag events and door openings are published separately and never filtered
// here, so that RQ3 can be scored both with BLE alone and with the door sensor.
#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <BLEDevice.h>

const char* WIFI_SSID = "Iotlab-Wlan";     // WPA2-Personal network (not eduroam)
const char* WIFI_PASS = "iotlab2025";      // do not commit the real password
const char* BROKER = "192.168.1.235";      // IP address of the fog node on Iotlab-Wlan
const char* TAG_TOPIC = "workshop/exit/tag";
const char* DOOR_TOPIC = "workshop/exit/door";

const int RSSI_THRESHOLD = -60;           // dBm; stronger than this = at the door. Calibrate!
const int NEEDED_SCANS = 2;               // scans in a row above the threshold
const int SCAN_SECONDS = 1;
const unsigned long COOLDOWN_MS = 30000;  // per tag, between two messages

const int DOOR_PIN = 4;                   // GPIO 4 (D4) to GND = door closed
const int DOOR_OPEN_LEVEL = HIGH;         // contact open (wire removed) = door open
const unsigned long DOOR_DEBOUNCE_MS = 1000;

const char* TAGS[] = {"TOOL-01", "TOOL-02", "TOOL-03"};
const int NUM_TAGS = sizeof(TAGS) / sizeof(TAGS[0]);
int bestRssi[NUM_TAGS];          // strongest RSSI in the current scan; -127 = not seen
int strongScans[NUM_TAGS];       // scans in a row above the threshold
unsigned long lastSent[NUM_TAGS];

// Set by the interrupt, so a door opening is not missed during a BLE scan.
volatile bool doorOpened = false;
volatile unsigned long doorOpenedAt = 0;

WiFiClient wifi;
PubSubClient mqtt(wifi);
BLEScan* scan;

void IRAM_ATTR onDoorChange() {
  unsigned long now = millis();
  if (digitalRead(DOOR_PIN) == DOOR_OPEN_LEVEL && now - doorOpenedAt > DOOR_DEBOUNCE_MS) {
    doorOpenedAt = now;
    doorOpened = true;
  }
}

class ScanCallbacks : public BLEAdvertisedDeviceCallbacks {
  void onResult(BLEAdvertisedDevice dev) override {
    if (!dev.haveName()) return;
    String name = String(dev.getName().c_str());
    for (int i = 0; i < NUM_TAGS; i++) {
      if (name == TAGS[i] && dev.getRSSI() > bestRssi[i]) bestRssi[i] = dev.getRSSI();
    }
  }
};

void connectMqtt() {
  while (WiFi.status() != WL_CONNECTED) {
    Serial.println("Waiting for Wi-Fi...");
    delay(500);
  }
  while (!mqtt.connected()) {
    Serial.printf("Connecting to MQTT broker... state %d\n", mqtt.state());
    if (mqtt.connect("exit-scanner", "workshop/status/exit-scanner", 1, true, "offline")) {
      mqtt.publish("workshop/status/exit-scanner", "online", true);
    } else {
      delay(2000);
    }
  }
}

// Publishes a door opening recorded by the interrupt, with how long ago it happened.
void publishDoor() {
  if (!doorOpened) return;
  noInterrupts();
  unsigned long agoMs = millis() - doorOpenedAt;
  doorOpened = false;
  interrupts();
  char payload[60];
  snprintf(payload, sizeof(payload), "{\"event\":\"open\",\"ago_ms\":%lu}", agoMs);
  mqtt.publish(DOOR_TOPIC, payload);
  Serial.printf("Published %s\n", payload);
}

void setup() {
  Serial.begin(115200);
  pinMode(DOOR_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(DOOR_PIN), onDoorChange, CHANGE);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  mqtt.setServer(BROKER, 1883);
  mqtt.setKeepAlive(60);
  mqtt.setSocketTimeout(10);
  for (int i = 0; i < NUM_TAGS; i++) { strongScans[i] = 0; lastSent[i] = 0; }

  BLEDevice::init("");
  scan = BLEDevice::getScan();
  scan->setAdvertisedDeviceCallbacks(new ScanCallbacks(), true);  // true = report every advertisement
  scan->setActiveScan(true);
  scan->setInterval(100);
  scan->setWindow(99);
}

void loop() {
  connectMqtt();
  mqtt.loop();
  publishDoor();

  for (int i = 0; i < NUM_TAGS; i++) bestRssi[i] = -127;
  scan->start(SCAN_SECONDS, false);  // blocks for SCAN_SECONDS
  scan->clearResults();
  publishDoor();

  Serial.printf("Door: %s\n", digitalRead(DOOR_PIN) == DOOR_OPEN_LEVEL ? "open" : "closed");
  for (int i = 0; i < NUM_TAGS; i++) {
    Serial.printf("%s: %d dBm\n", TAGS[i], bestRssi[i]);  // use this output to calibrate
    strongScans[i] = (bestRssi[i] >= RSSI_THRESHOLD) ? strongScans[i] + 1 : 0;
    bool cooledDown = lastSent[i] == 0 || millis() - lastSent[i] > COOLDOWN_MS;
    if (strongScans[i] >= NEEDED_SCANS && cooledDown) {
      char payload[80];
      snprintf(payload, sizeof(payload), "{\"tag\":\"%s\",\"rssi\":%d}", TAGS[i], bestRssi[i]);
      mqtt.publish(TAG_TOPIC, payload);
      Serial.printf("Published %s\n", payload);
      lastSent[i] = millis();
      strongScans[i] = 0;
    }
  }
}