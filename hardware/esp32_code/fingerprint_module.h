#pragma once
#include <Arduino.h>
#include "config.h"

/*
  Biometric (Fingerprint) Module — SIMULATED / HARDWARE-READY INTERFACE.

  IMPORTANT: No physical fingerprint sensor was found in the existing project files
  or BoM. When FINGERPRINT_HW == 0, this module returns a clearly marked simulated
  verification flag and NEVER claims physical biometric sensing occurred.

  Never store raw fingerprint images or templates in the backend database.
*/
struct BiometricResult {
  bool verified;
  const char* mode;  // "simulated" or "hardware"
};

class FingerprintModule {
public:
  bool begin() {
#if FINGERPRINT_HW
    // Integration stub for physical UART sensor (e.g., R307 / AS608) once confirmed in BoM.
    // Initialize Serial2.begin(57600, SERIAL_8N1, PIN_FP_RX, PIN_FP_TX) and sensor library here.
    Serial.println("[BIO] FINGERPRINT_HW=1 selected, sensor driver integration pending BoM confirmation.");
    return false;
#else
    Serial.println("[BIO] Simulated/hardware-ready mode (FINGERPRINT_HW=0)");
    return true;
#endif
  }

  BiometricResult verify(const String& cardUid) {
#if FINGERPRINT_HW
    (void)cardUid;
    // Fail-closed until real sensor driver is integrated and tested on hardware.
    return {false, "hardware"};
#else
    // Simulated check: registered demo UID 04A1B2C3 passes; others simulated explicitly.
    bool ok = (cardUid == "04A1B2C3");
    Serial.printf("[BIO][SIMULATED] card=%s verified=%s\n", cardUid.c_str(), ok ? "true" : "false");
    return {ok, "simulated"};
#endif
  }
};
