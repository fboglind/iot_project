// BLE item tag for an Arduino Nano 33 BLE Sense (library: ArduinoBLE).
#include <ArduinoBLE.h>

const char* TAG_NAME = "TOOL-03";  // TODO: unique per tag, same as in the items table

void setup() {
  // No "while (!Serial)" here: on a power bank there is no USB serial port.
  Serial.begin(115200);
  if (!BLE.begin()) {
    while (true) {}  // BLE failed to start
  }
  BLE.setLocalName(TAG_NAME);
  BLE.setAdvertisingInterval(160);  // 160 x 0.625 ms = 100 ms
  BLE.advertise();
}

void loop() {
  BLE.poll();
}
