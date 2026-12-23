#pragma once
#include <Arduino.h>
#include "config.h"

#if !SIM_MODE
#include <Wire.h>
#include <Adafruit_PN532.h>
#endif

/*
  NFC module interface.
  Evidenced in existing project: PN532 over I2C (verify physical DIP switches = I2C).
  SECURITY RULE: Reads card UID only. Never stores genomic data on the NFC card.
*/
class NfcModule {
#if !SIM_MODE
  Adafruit_PN532 nfc;
#else
  int simIndex = 0;
  const char* simCards[3] = {"04A1B2C3", "04D4E5F6", "DEADBEEF"};
#endif

public:
#if !SIM_MODE
  NfcModule() : nfc(-1, -1, &Wire) {}
#endif

  bool begin() {
#if !SIM_MODE
    nfc.begin();
    uint32_t ver = nfc.getFirmwareVersion();
    if (!ver) {
      Serial.println("[NFC] PN532 not detected. Check I2C switches and wiring.");
      return false;
    }
    nfc.SAMConfig();
    Serial.printf("[NFC] PN532 ready (FW %lu.%lu)\n", (ver >> 16) & 0xFF, (ver >> 8) & 0xFF);
    return true;
#else
    Serial.println("[NFC] SIM_MODE enabled (button cycles test UIDs)");
    return true;
#endif
  }

  bool readCardUid(String& outUid) {
#if !SIM_MODE
    uint8_t uid[7] = {0};
    uint8_t len = 0;
    if (!nfc.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &len, 500)) {
      return false;
    }
    outUid = "";
    for (uint8_t i = 0; i < len; i++) {
      if (uid[i] < 0x10) outUid += "0";
      outUid += String(uid[i], HEX);
    }
    outUid.toUpperCase();
    return true;
#else
    outUid = String(simCards[simIndex]);
    simIndex = (simIndex + 1) % 3;
    return true;
#endif
  }
};
