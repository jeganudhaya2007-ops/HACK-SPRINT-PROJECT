# GenoSecure — 2 to 3 Minute Demo Video Script (`video_script.md`)

**Target length:** 2:35–2:50  
**Rule:** Show only actual working software or clearly labeled simulations (never claim simulated biometrics are physical hardware).

## Script Timeline

| Time | Visual on Screen | Spoken Script |
|---|---|---|
| **0:00–0:20** | Title slide / Portal (`/`) | "Hi, we are Team GenoSecure presenting Phase 2 of our consent-driven genomic record access system. Genomic data is permanent and sensitive—patients need secure control over who sees it." |
| **0:20–0:45** | `ARCHITECTURE.md` diagram + `circuit_schematic.svg` + `CAD/renders/enclosure_views.png` | "GenoSecure connects an ESP32 edge device using PN532 NFC, an SSD1306 OLED, status LEDs, and a buzzer to a Python FastAPI backend with separate Patient and Doctor dashboards. Only a random card UID is stored on the NFC card—never genomic data." |
| **0:45–1:15** | `/simulator` (Scenario A) or Wokwi browser run | "Here is our software simulation console running against the real FastAPI backend. When patient Arun taps card `04A1B2C3`, NFC is verified, biometric status is checked—currently a simulated hardware-ready interface—and the request awaits explicit consent." |
| **1:15–1:40** | `/patient` (log in as `arun@demo.local`) | "On the Patient Dashboard, Arun owns the consent decision. He sees pending doctor requests, approves or rejects them, can deactivate a lost card instantly, and audits every access event." |
| **1:40–2:05** | `/doctor` (log in as `priya@demo.local` or `ravi@demo.local`) | "On the Doctor Dashboard, clinicians can only search a non-sensitive directory first. Once all checks pass and the patient approves, only the approved scope—medical, genomic, or both—is returned. Here we show least-privilege enforcement live." |
| **2:05–2:25** | `/simulator` (Scenarios B, C, E, F) | "If an unknown card is tapped, biometrics fail, an unauthorized doctor tries access, or the backend goes offline, GenoSecure fails closed—red LED, `ACCESS DENIED`, zero data exposed, and every event logged." |
| **2:25–2:45** | VS Code terminal showing `27 passed` + Team Contribution slide | "All 27 automated backend, security, and Scenario A–F tests pass. Next steps are adding a physical fingerprint sensor, HTTPS/TLS, and hospital field observations. Thank you!" |

## Recording Checklist
- [ ] Start backend cleanly (`python backend/run_genosecure.py`)
- [ ] Record at 1080p with clear microphone audio
- [ ] Keep banner `"Synthetic Demo Data Only / Simulated Biometric Mode"` visible
- [ ] Record real Wokwi run (or label clearly as simulation console)
- [ ] Include a brief team member intro / contribution slide
- [ ] Verify video length is under 3:00
