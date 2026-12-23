# Feasibility, Cost & Limitations Report (`FEASIBILITY_AND_LIMITATIONS.md`)

## 1. Capability Classification (Honest Breakdown)

| Capability | Status | Details |
|---|---|---|
| FastAPI backend, auth (`scrypt`), signed tokens, RBAC, replay guard, SQLite DB | **Implemented & Tested** | Verified with 27/27 automated pytest tests |
| Patient Dashboard (`/patient`) & Doctor Dashboard (`/doctor`) | **Implemented & Live-Tested** | Served directly by FastAPI (no external CDN dependencies) |
| Least-privilege scope enforcement (`medical` vs `genomic`) | **Implemented & Tested** | Scenario A test confirms genomic records stay withheld for `medical`-only grants |
| Audit logging & emergency break-glass | **Implemented & Tested** | Reason ≥ 5 chars required; every decision logged |
| Software Scenario Simulator A–F (`/simulator`) | **Simulated Only** | Calls real backend logic using simulated NFC & biometric flags |
| Wokwi ESP32 Circuit (`wokwi/diagram.json`, `genebridge_sim.ino`) | **Files Ready (Run in Browser)** | JSON validated; execution inside Wokwi UI must be performed by the team |
| ESP32 Firmware (`firmware/genebridge.ino`, `hardware/esp32_code/*`) | **Not Compiled Locally** | `arduino-cli` / PlatformIO not installed here; requires Arduino IDE/PlatformIO |
| Physical NFC Hardware (PN532) | **Requires Physical Hardware** | Evidenced in code; physical board verification & tap latency logs TBD |
| Fingerprint Sensor | **Simulated / Hardware-Ready Interface** | Not present in existing files or BoM; physical integration is a future addition |
| CAD Enclosure (`.scad`, `.stl`, blueprint PNG) | **Generated (No STEP)** | STL/PNG generated via Python (`numpy` + `matplotlib`); verify caliper fit before printing |
| Hospital Field Visit | **Not Yet Collected** | Blank template provided in `FIELD_VISIT.md` |

## 2. Cost Assessment
- **Actual BoM prices were not supplied.** Do not fabricate prices.
- Fill actual purchase totals here once receipts/BoM are collected:
  - ESP32 DevKit v1: **TBD**
  - PN532 NFC Reader + cards: **TBD**
  - SSD1306 OLED (128×64): **TBD**
  - LEDs (×2), 220 Ω resistors (×2), buzzer, push button(s), wires, USB supply: **TBD**
  - Optional fingerprint sensor (e.g., R307/AS608): **TBD**
  - 3D printed enclosure (PLA/PETG): **TBD**

## 3. Technical & Security Limitations
1. **HTTP on LAN:** Prototype uses plaintext `http://` on a local hotspot; production requires **HTTPS/TLS** (with certificate pinning or mTLS on ESP32).
2. **Demo token secret & device key:** Defaults (`dev-only-...`, `terminal-demo-key`) are strictly for local demo — set environment variables in production.
3. **SQLite concurrency:** Ideal for prototype/single clinic terminal; multi-hospital deployment should migrate to **PostgreSQL**.
4. **No physical biometric sensing yet:** Fingerprint verification is currently simulated via software flags until a physical sensor is purchased and integrated.
5. **No real clinical dataset:** Synthetic records only; clinical deployment requires regulatory/ethics approval (e.g., DPDP Act, HIPAA-equivalent controls).
6. **Hardware CAD tolerances:** Enclosure cutouts require final verification against purchased PCB revisions before manufacturing.

## 4. What Can Be Demonstrated Realistically in Phase 2
1. Live **Patient Dashboard** + **Doctor Dashboard** + **Scenario A–F Software Simulator**.
2. Automated **27-test security & workflow verification**.
3. **Wokwi ESP32 circuit simulation** in browser (OLED + LEDs + buzzer + blue button).
4. **3D enclosure design** (`.scad` + `.stl` + orthographic views) and **SVG circuit schematic**.
5. Physical **ESP32 + PN532** live tap *(only after your team wires, flashes, and logs serial latency)*.
