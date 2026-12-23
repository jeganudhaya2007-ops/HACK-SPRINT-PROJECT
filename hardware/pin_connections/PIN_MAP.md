# GenoSecure Pin Connections (`PIN_MAP.md`)

> **Source of truth:** Only pins present in existing `genebridge/firmware/genebridge.ino` and `genebridge/wokwi/diagram.json` are marked **Evidenced**. Physical BoM verification is still **TBD**.

| Module | Module Pin | ESP32 GPIO | Protocol / Role | Evidence Status |
|---|---|---|---|---|
| SSD1306 OLED (128×64, `0x3C`) | `VCC` | `3V3` | Power (3.3 V) | Evidenced in code + Wokwi |
| SSD1306 OLED | `GND` | `GND` | Ground | Evidenced in code + Wokwi |
| SSD1306 OLED | `SDA` | `GPIO21` | I2C Data | Evidenced in code + Wokwi |
| SSD1306 OLED | `SCL` | `GPIO22` | I2C Clock | Evidenced in code + Wokwi |
| PN532 NFC Reader (`0x24`) | `VCC` | `3V3` *(verify board rating)* | Power | Evidenced in `genebridge.ino` (physical check TBD) |
| PN532 NFC Reader | `GND` | `GND` | Ground | Evidenced in `genebridge.ino` |
| PN532 NFC Reader | `SDA` | `GPIO21` | Shared I2C Data | Evidenced in `genebridge.ino` |
| PN532 NFC Reader | `SCL` | `GPIO22` | Shared I2C Clock | Evidenced in `genebridge.ino` |
| Green LED + 220 Ω resistor | `Anode (+)` | `GPIO26` | Output (Access Granted) | Evidenced in code + Wokwi |
| Red LED + 220 Ω resistor | `Anode (+)` | `GPIO27` | Output (Denied / Error) | Evidenced in code + Wokwi |
| Active Buzzer | `Positive (+)` | `GPIO25` | Output (Audio Alert) | Evidenced in code + Wokwi |
| Push Button (blue) | `Pin 1` | `GPIO4` | `INPUT_PULLUP` (SIM tap) | Evidenced in `diagram.json` (1 button) |
| Push Button (blue) | `Pin 2` | `GND` | Ground | Evidenced in `diagram.json` |
| Fingerprint Sensor *(optional)* | `TX` / `RX` | `GPIO16` / `GPIO17` | UART2 (`Serial2`) | **TBD — Not in BoM/existing files** |
