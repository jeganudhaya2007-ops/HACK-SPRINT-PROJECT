# Hardware Testing & Bring-Up Checklist (`HARDWARE_TESTING.md`)

> **Status:** Checklist prepared — **NOT executed on physical hardware** by this assistant (no ESP32 attached here). Record real observations and latency measurements during lab testing.

## 1. Required Arduino Libraries
- `Adafruit PN532`
- `Adafruit SSD1306`
- `Adafruit GFX Library`
- `ArduinoJson` (v7)

## 2. Flashing Instructions (Arduino IDE)
1. Install the ESP32 board package (`esp32 by Espressif Systems`).
2. Copy all files in `hardware/esp32_code/` into a sketch folder named `genosecure_main/`.
3. Edit `config.h`: set `SIM_MODE 0`, `WIFI_SSID`, `WIFI_PASS`, `SERVER_URL` (laptop LAN IP running GenoSecure backend), and `DEVICE_KEY` (matching `GENOSECURE_DEVICE_KEY`).
4. Select board **ESP32 Dev Module**, choose COM port, and click **Upload**.
5. Open Serial Monitor at **115200 baud**.

## 3. Expected Serial Monitor Output (Example Format)
```text
=== GenoSecure Edge Device Booting ===
[NFC] PN532 ready (FW 1.6)
[BIO] Simulated/hardware-ready mode (FINGERPRINT_HW=0)
[WIFI] Connected
[READY] Waiting for NFC card...
[NFC] Card detected UID=04A1B2C3
[BIO][SIMULATED] card=04A1B2C3 verified=true
[API] allowed (granted=1) in NNN ms
[RESULT] ACCESS GRANTED (allowed)
```

## 4. Physical Bring-Up Test Table (Fill During Lab Test)
| Test | Expected | Actual Result | Pass/Fail |
|---|---|---|---|
| ESP32 boot & OLED `0x3C` init | OLED shows `BOOTING...` then `TAP CARD` | *TBD (physical)* | ☐ |
| PN532 detection | Serial prints `PN532 ready` | *TBD (physical)* | ☐ |
| Valid NFC card tap (`04A1B2C3`) | Green LED + short beep + `ACCESS GRANTED` | *TBD (physical)* | ☐ |
| Unknown NFC card tap | Red LED + long beep + `CARD INVALID` | *TBD (physical)* | ☐ |
| Green/Red LED + buzzer polarity | Correct LED lights & buzzer sounds | *TBD (physical)* | ☐ |
| Wi-Fi/Backend disconnected | Red LED + `SERVER ERROR` / no offline access | *TBD (physical)* | ☐ |
| Tap-to-result latency (10 taps) | Record avg/min/max ms from serial | *TBD (physical)* | ☐ |
