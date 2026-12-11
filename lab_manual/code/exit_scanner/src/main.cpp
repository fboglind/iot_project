// Exit scanner: an ESP32 by the door scans for BLE item tags and publishes
// over MQTT when a tag's signal stays strong, i.e. the item is leaving.
#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <BLEDevice.h>

const char* WIFI_SSID = "YOUR-WIFI";      // TODO: WPA2-Personal network (not eduroam)
const char* WIFI_PASS = "YOUR-PASSWORD";  // TODO
const char* BROKER = "192.168.0.10";      // TODO: IP address of the fog node
const char* TOPIC = "workshop/exit/tag";

const int RSSI_THRESHOLD = -60;           // dBm; stronger than this = at the door. Calibrate!
const int NEEDED_SCANS = 2;               // scans in a row above the threshold
const int SCAN_SECONDS = 1;
const unsigned long COOLDOWN_MS = 30000;  // per tag, between two messages

const char* TAGS[] = {"TOOL-01", "TOOL-02", "TOOL-03"};
const int NUM_TAGS = sizeof(TAGS) / sizeof(TAGS[0]);
int bestRssi[NUM_TAGS];          // strongest RSSI in the current scan; -127 = not seen
int strongScans[NUM_TAGS];       // scans in a row above the threshold
unsigned long lastSent[NUM_TAGS];

WiFiClient wifi;
PubSubClient mqtt(wifi);
BLEScan* scan;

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
    Serial.println("Connecting to MQTT broker...");
    if (mqtt.connect("exit-scanner", "workshop/status/exit-scanner", 1, true, "offline")) {
      mqtt.publish("workshop/status/exit-scanner", "online", true);
    } else {
      delay(2000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  mqtt.setServer(BROKER, 1883);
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

  for (int i = 0; i < NUM_TAGS; i++) bestRssi[i] = -127;
  scan->start(SCAN_SECONDS, false);  // blocks for SCAN_SECONDS
  scan->clearResults();

  for (int i = 0; i < NUM_TAGS; i++) {
    Serial.printf("%s: %d dBm\n", TAGS[i], bestRssi[i]);  // use this output to calibrate
    strongScans[i] = (bestRssi[i] >= RSSI_THRESHOLD) ? strongScans[i] + 1 : 0;
    bool cooledDown = lastSent[i] == 0 || millis() - lastSent[i] > COOLDOWN_MS;
    if (strongScans[i] >= NEEDED_SCANS && cooledDown) {
      char payload[80];
      snprintf(payload, sizeof(payload), "{\"tag\":\"%s\",\"rssi\":%d}", TAGS[i], bestRssi[i]);
      mqtt.publish(TOPIC, payload);
      Serial.printf("Published %s\n", payload);
      lastSent[i] = millis();
      strongScans[i] = 0;
    }
  }
}
