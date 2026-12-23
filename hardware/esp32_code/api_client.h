#pragma once
#include <Arduino.h>
#include "config.h"

#if !SIM_MODE
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#endif

struct VerifyResponse {
  bool reachable;
  bool granted;
  String result;
  String line1;
  String line2;
};

class ApiClient {
  unsigned long nonceCounter = 0;

public:
  void connectWifi() {
#if !SIM_MODE
    WiFi.begin(WIFI_SSID, WIFI_PASS);
    unsigned long t0 = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) {
      delay(300);
    }
    Serial.println(WiFi.status() == WL_CONNECTED ? "[WIFI] Connected" : "[WIFI] Connection FAILED");
#endif
  }

  VerifyResponse verify(const String& cardUid, bool bioVerified, const char* bioMode) {
#if SIM_MODE
    (void)bioMode;
    // Local simulation table mirroring Scenario A-C for offline Wokwi demos
    if (cardUid == "DEADBEEF") {
      return {true, false, "unknown_card", "CARD INVALID", cardUid};
    }
    if (!bioVerified) {
      return {true, false, "biometric_failed", "BIO FAILED", "ACCESS DENIED"};
    }
    if (cardUid == "04A1B2C3") {
      return {true, true, "allowed", "ACCESS GRANTED", cardUid};
    }
    return {true, false, "expired", "CONSENT END", cardUid};
#else
    if (WiFi.status() != WL_CONNECTED) connectWifi();
    if (WiFi.status() != WL_CONNECTED) {
      // Fail-closed: never grant offline access
      return {false, false, "network_error", "WIFI ERROR", "NO OFFLINE ACCESS"};
    }

    nonceCounter++;
    String nonce = String(DEVICE_ID) + "-" + String(millis()) + "-" + String(nonceCounter);

    HTTPClient http;
    http.setTimeout(HTTP_TIMEOUT_MS);
    http.begin(SERVER_URL);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("x-device-key", DEVICE_KEY);
    http.addHeader("x-device-id", DEVICE_ID);
    http.addHeader("x-request-nonce", nonce);

    String payload = String("{\"card_id\":\"") + cardUid +
                     "\",\"doctor_id\":" + String(DOCTOR_ID) +
                     ",\"biometric_verified\":" + (bioVerified ? "true" : "false") +
                     ",\"biometric_mode\":\"" + bioMode + "\"}";

    unsigned long t0 = millis();
    int code = http.POST(payload);
    if (code != 200) {
      Serial.printf("[API] HTTP error %d (fail-closed)\n", code);
      http.end();
      return {false, false, "backend_error", "SERVER ERROR", String(code)};
    }

    JsonDocument doc;
    DeserializationError err = deserializeJson(doc, http.getString());
    http.end();
    if (err) {
      Serial.printf("[API] JSON parse error: %s\n", err.c_str());
      return {false, false, "bad_response", "BAD RESPONSE", "ACCESS DENIED"};
    }

    bool granted = doc["granted"] | false;
    const char* res = doc["result"] | "error";
    const char* l1 = doc["oled"][0] | "ERROR";
    const char* l2 = doc["oled"][1] | "";
    Serial.printf("[API] %s (granted=%d) in %lu ms\n", res, granted, millis() - t0);
    return {true, granted, String(res), String(l1), String(l2)};
#endif
  }
};
