/*
  GenoSecure Modular ESP32 Firmware (Phase 2)
  - Preserves legacy genebridge/firmware/genebridge.ino untouched.
  - Fingerprint sensor is treated as SIMULATED / HARDWARE-READY until BoM confirms physical sensor.
  - Fail-closed: network or backend errors never grant offline access.
*/
#include "config.h"
#include "display_module.h"
#include "indicators.h"
#include "nfc_module.h"
#include "fingerprint_module.h"
#include "api_client.h"

DisplayModule display;
Indicators indicators;
NfcModule nfc;
FingerprintModule fingerprint;
ApiClient api;

void setup() {
  Serial.begin(115200);
  Serial.println("\n=== GenoSecure Edge Device Booting ===");

  indicators.begin();
  display.begin();
  display.show("BOOTING...", "GenoSecure Init");

  bool nfcOk = nfc.begin();
  if (!nfcOk) {
    display.show("NO PN532", "check wiring/I2C");
    indicators.signalDenied();
    while (true) delay(1000);
  }

  fingerprint.begin();
#if !SIM_MODE
  display.show("WIFI...", WIFI_SSID);
  api.connectWifi();
#endif

  display.show("TAP CARD", SIM_MODE ? "SIM: press btn" : "ready");
  Serial.println("[READY] Waiting for NFC card...");
}

void loop() {
#if SIM_MODE
  if (!indicators.tapButtonPressed()) {
    delay(25);
    return;
  }
#endif

  String cardUid;
  if (!nfc.readCardUid(cardUid)) {
    delay(100);
    return;
  }

  Serial.printf("[NFC] Card detected UID=%s\n", cardUid.c_str());
  display.show("VERIFY BIO", cardUid.c_str());
  delay(250);

  BiometricResult bio = fingerprint.verify(cardUid);
  display.show("CHECKING...", bio.mode);

  VerifyResponse resp = api.verify(cardUid, bio.verified, bio.mode);
  display.show(resp.line1.c_str(), resp.line2.c_str());

  if (resp.granted) {
    Serial.printf("[RESULT] ACCESS GRANTED (%s)\n", resp.result.c_str());
    indicators.signalGranted();
  } else {
    Serial.printf("[RESULT] ACCESS DENIED (%s)\n", resp.result.c_str());
    indicators.signalDenied();
  }

  display.show("TAP CARD", SIM_MODE ? "SIM: press btn" : "ready");
#if SIM_MODE
  while (indicators.tapButtonPressed()) delay(10);
#else
  delay(800);
#endif
}
