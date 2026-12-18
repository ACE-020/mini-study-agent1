#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLECharacteristic.h>

#define SERVICE_UUID        "b7c4d2a1-8e5f-4c70-9123-8876543210ab"
#define CHARACTERISTIC_UUID "a910f37d-7b82-4211-9001-abcdef123456"

BLEServer* pServer = nullptr;
BLECharacteristic* pCharacteristic = nullptr;

class MyServerCallBack : public BLEServerCallbacks {
  void onConnect(BLEServer* pServer) override {
    Serial.println("connect");
  }
  void onDisconnect(BLEServer* pServer) override {
    Serial.println("disconnect");
    BLEAdvertising* pAdvertising = pServer->getAdvertising();
    pAdvertising->start();
  }
};

class MyCallBack : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* pCharacteristic) override {
    String value = pCharacteristic->getValue();
    Serial.print("Received: ");
    Serial.println(value);
  }
};

void setup() {
  Serial.begin(115200);
  BLEDevice::init("ESP32_BLE");
  pServer = BLEDevice::createServer();

  BLEService* pService = pServer->createService(SERVICE_UUID);

  pServer->setCallbacks(new MyServerCallBack);

  pCharacteristic = pService->createCharacteristic(
    CHARACTERISTIC_UUID,
    BLECharacteristic::PROPERTY_READ |
    BLECharacteristic::PROPERTY_WRITE
  );
  pCharacteristic->setValue("Hello World");
  pCharacteristic->setCallbacks(new MyCallBack);

  pService->start();

  BLEAdvertising* pAdvertising = pServer->getAdvertising();
  pAdvertising->addServiceUUID(SERVICE_UUID);
  pAdvertising->setScanResponse(true);
  pAdvertising->start();

  Serial.println("BLE 广播中");
}

void loop() {

}
