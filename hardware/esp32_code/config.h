#pragma once
/*
  GenoSecure Edge Device Configuration
  DO NOT commit real Wi-Fi passwords or production device keys.

  Evidence note from existing project files:
  - NFC module evidenced in genebridge/firmware/genebridge.ino: PN532 (I2C)
  - Buttons evidenced in genebridge/wokwi/diagram.json: 1 blue push button (GPIO4, SIM_MODE)
  - Fingerprint sensor: NOT found in existing BoM/files -> SIMULATED / HARDWARE-READY ONLY
*/

#define SIM_MODE 1           // 1 = simulated card/biometric flow, 0 = physical PN532 hardware
#define FINGERPRINT_HW 0     // 0 = simulated/software-ready interface, 1 = real UART sensor (TBD)

// Network & Backend (replace locally before flashing real hardware)
static const char* WIFI_SSID   = "YOUR_WIFI_SSID";
static const char* WIFI_PASS   = "YOUR_WIFI_PASSWORD";
static const char* SERVER_URL  = "http://192.168.1.10:8000/api/device/verify";
static const char* DEVICE_ID   = "ESP32-TERM-01";
static const char* DEVICE_KEY  = "CHANGE_ME_OR_MATCH_GENOSECURE_DEVICE_KEY";
static const int   DOCTOR_ID   = 1;

// Verified GPIO assignments from existing genebridge.ino & wokwi/diagram.json
#define PIN_I2C_SDA   21
#define PIN_I2C_SCL   22
#define PIN_GREEN_LED 26
#define PIN_RED_LED   27
#define PIN_BUZZER    25
#define PIN_BTN_TAP    4     // Blue push button (evidenced in wokwi/diagram.json)

// Optional future UART pins for fingerprint sensor (NOT confirmed in BoM)
#define PIN_FP_RX     16     // Proposed ESP32 RX2 <- Sensor TX (TBD)
#define PIN_FP_TX     17     // Proposed ESP32 TX2 -> Sensor RX (TBD)

#define OLED_ADDR     0x3C
#define HTTP_TIMEOUT_MS 5000
