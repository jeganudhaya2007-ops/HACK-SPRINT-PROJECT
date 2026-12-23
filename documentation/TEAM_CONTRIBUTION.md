# Team Contribution Tracker (`TEAM_CONTRIBUTION.md`)

> **Status note:** Initial role allocations are listed as planned responsibilities from the project brief. Individual sign-off and physical hardware evidence must be updated by each team member before final evaluation submission.

| Team Member | Assigned Module | Prototype Artifacts in Repo | Status / Verification Needed |
|---|---|---|---|
| **Nisand** | ESP32, NFC & embedded development | `firmware/genebridge.ino`, `hardware/esp32_code/*` | Firmware code ready; **physical ESP32 + PN532 flashing & latency logs TBD** |
| **Jegan Udhaya S** | Backend development, FastAPI & system integration | `backend/app.py`, `backend/genosecure/*`, `backend/tests/*` | Backend & 27 automated tests implemented and verified locally |
| **Bhakeyalakshmi** | Medical data processing & genomic intelligence | `dataset/*.csv`, `backend/database_schema.md`, synthetic genomic schema | Synthetic data structure ready; **team to confirm dataset & field-visit entries** |
| **Bharaneedharan** | Circuit design, OLED & hardware integration | `wokwi/diagram.json`, `hardware/CIRCUIT_DESIGN.md`, `hardware/circuit_design/circuit_schematic.svg`, `hardware/pin_connections/PIN_MAP.md` | Design & Wokwi JSON verified; **physical BoM & wiring photo evidence TBD** |
| **Abarna** | Software development | `frontend/patient/*`, `frontend/doctor/*` | Dashboards implemented; **team review & screenshots TBD** |
| **Navani** | Software development & integration | `simulation/source/*`, `simulation/test_scenarios/*`, integration testing | Simulation console wired to backend; **Wokwi browser run screenshots TBD** |

*Every member should review their listed files, run their module locally, and be prepared to explain their actual contribution during evaluation.*
