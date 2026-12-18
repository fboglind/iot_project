// BLE item tag for an ESP32: advertises its name ten times a second.
#include <Arduino.h>
#include <BLEDevice.h>

const char* TAG_NAME = "TOOL-01";  // TODO: unique per tag, same as in the items table
// const char* TAG_NAME = "TOOL-02";  // TODO: unique per tag, same as in the items table
//const char* TAG_NAME = "TOOL-03";  // TODO: unique per tag, same as in the items table
// const char* TAG_NAME = "TOOL-01";  // TODO: unique per tag, same as in the items table

void setup() {
  Serial.begin(115200);
  BLEDevice::init(TAG_NAME);
  BLEAdvertising* adv = BLEDevice::getAdvertising();
  BLEAdvertisementData data;
  data.setFlags(0x06);       // general discoverable, BLE only
  data.setName(TAG_NAME);    // the exit scanner looks for this name
  adv->setAdvertisementData(data);
  adv->setMinInterval(160);  // 160 x 0.625 ms = 100 ms
  adv->setMaxInterval(160);
  BLEDevice::startAdvertising();
  Serial.printf("Advertising as %s\n", TAG_NAME);
}

void loop() {
  delay(1000);
}
