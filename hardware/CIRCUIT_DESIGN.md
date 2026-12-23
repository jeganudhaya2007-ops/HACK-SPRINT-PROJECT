# GenoSecure Circuit Design (`CIRCUIT_DESIGN.md`)

> **Honesty notice:** This document is a circuit design and schematic derived strictly from the existing `genebridge/firmware/genebridge.ino` and `genebridge/wokwi/diagram.json`. **No physical BoM file was provided**, so component prices and physical inventory remain **TBD**. This document is **not** a claim of completed physical hardware testing.

## 1. Visual Schematic
See: [`circuit_design/circuit_schematic.svg`](circuit_design/circuit_schematic.svg)

## 2. Bill of Materials Status
| Component | Qty | Role | Source Status | Approx. Price |
|---|---|---|---|---|
| ESP32 DevKit v1 | 1 | Edge microcontroller (Wi-Fi + 3.3 V logic) | Evidenced in code + Wokwi | **TBD** |
| PN532 NFC Reader Module (I2C mode) | 1 | Reads ISO14443A card UID only | Evidenced in `genebridge.ino` (confirm physical board is PN532, not RC522) | **TBD** |
| NFC Card (ISO14443A) | 1–3 | Random patient card UID only | Evidenced conceptually | **TBD** |
| SSD1306 OLED (128×64, I2C `0x3C`) | 1 | Device status display | Evidenced in code + Wokwi | **TBD** |
| Green LED (5 mm) | 1 | Access granted indicator | Evidenced in code + Wokwi | **TBD** |
| Red LED (5 mm) | 1 | Denied / error indicator | Evidenced in code + Wokwi | **TBD** |
| 220 Ω Resistor | 2 | Current limiting for LEDs | Evidenced in code + Wokwi | **TBD** |
| Active Buzzer (3.3 V compatible) | 1 | Success/failure audible alert | Evidenced in code + Wokwi | **TBD** |
| Push Button (blue tactile) | 1 | Simulated card tap in Wokwi | Evidenced in `diagram.json` (extra Confirm/Cancel buttons **TBD**) | **TBD** |
| Fingerprint Sensor (e.g., R307/AS608) | 0/1 | Optional biometric verification | **NOT in existing files / TBD** | **TBD** |
| Jumper wires, breadboard, 5 V ≥ 1 A USB supply | Set | Prototyping & power | Implied | **TBD** |

## 3. Communication Protocols & Address Check
- **I2C Bus (`GPIO21` SDA, `GPIO22` SCL):**
  - `SSD1306 OLED`: address `0x3C`
  - `PN532 NFC Reader`: address `0x24`
  - **Result:** No I2C address conflict.
  - **PN532 switch setting:** Verify onboard DIP switches are set to **I2C** (typically `SET0 = 1, SET1 = 0` on Elechouse PN532 v3 — verify silkscreen on your board).
- **Digital GPIO Outputs:** `GPIO26` (Green LED), `GPIO27` (Red LED), `GPIO25` (Active Buzzer).
- **Digital GPIO Input:** `GPIO4` (Blue push button, internal pull-up enabled; active LOW).
- **Optional UART2 (`GPIO16` RX2, `GPIO17` TX2):** Reserved for future fingerprint sensor integration once confirmed in BoM.

## 4. Power & Electrical Safety Check
- **Logic voltage:** ESP32 GPIOs are strictly **3.3 V** (not 5 V tolerant).
- **LED current check:** With 3.3 V GPIO, red/green LED forward voltage (~2.0 V) and 220 Ω resistor: `(3.3 - 2.0) / 220 ≈ 5.9 mA` — safely below ESP32 per-pin limits.
- **Buzzer check:** Confirm your buzzer is low-current active type; if current draw exceeds ~20 mA, drive via an NPN transistor (e.g., 2N2222) + base resistor rather than directly from `GPIO25`.
- **Supply requirement:** Use a stable **5 V, ≥ 1 A** USB power source feeding the ESP32 DevKit regulator to handle Wi-Fi TX bursts + PN532 RF polling + OLED simultaneously.
- **Common ground:** Tie ESP32 `GND`, OLED `GND`, PN532 `GND`, LED cathodes, buzzer negative, and push button return to a single common ground rail.
