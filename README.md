# GenoSecure — STRIVE HackSprint Phase 2 Prototype

**Official Title:** *GenoSecure: A Biometric- and NFC-Authenticated Edge Device for Consent-Driven Access to Patient Genomic Records*  
*(Legacy baseline files under `genebridge/backend/app.py`, `firmware/genebridge.ino`, and `wokwi/` are preserved untouched for backward compatibility.)*

> **Prototype Honesty Notice:** All patient, doctor, and genomic data in this repository is **100% synthetic/fictional**. Fingerprint verification is currently implemented as a **simulated / hardware-ready interface** because no physical fingerprint sensor was present in the uploaded BoM/files.

---

## Quick Start (One Command in VS Code or Terminal)

```powershell
pip install -r requirements.txt
python backend/run_genosecure.py
```

Open in your browser:
- **Portal:** http://127.0.0.1:8000/
- **Patient Dashboard:** http://127.0.0.1:8000/patient
- **Doctor Dashboard:** http://127.0.0.1:8000/doctor
- **Simulation Console (Scenarios A–F):** http://127.0.0.1:8000/simulator
- **Swagger API Docs:** http://127.0.0.1:8000/docs

### Demo Accounts (Synthetic Only)
- **Patients:** `arun@demo.local` (`04A1B2C3`), `meena@demo.local` (`04D4E5F6`), `karthik@demo.local` (`04778899`) — password: `PatientDemo@123`
- **Authorized Doctors:** `priya@demo.local`, `ravi@demo.local` — password: `DoctorDemo@123`
- **Unauthorized Doctor (Scenario E):** `unauth@demo.local` — password: `DoctorDemo@123`
- **Default Edge Device Key:** `terminal-demo-key` (override via `GENOSECURE_DEVICE_KEY`)

---

## Run All Automated Tests (27 Tests)
```powershell
python -m pytest backend/test_app.py backend/tests/test_genosecure.py -v
```
See actual executed results in [`documentation/TEST_RESULTS.md`](documentation/TEST_RESULTS.md).

---

## Project Structure & Key Deliverables

| Folder / File | Description |
|---|---|
| `backend/genosecure/` | Modular FastAPI backend (`scrypt` auth, signed bearer tokens, RBAC, replay protection, least-privilege consent, audit logging) |
| `backend/app.py`, `backend/test_app.py` | Preserved original GeneBridge prototype & 12 legacy tests |
| `backend/database_schema.md` | Relational schema & Mermaid ER diagram |
| `frontend/patient/`, `frontend/doctor/` | Responsive Patient & Doctor Dashboards (offline-ready HTML/CSS/JS) |
| `simulation/` | Interactive Scenario A–F software simulation console & JSON definitions |
| `hardware/esp32_code/` | Modular ESP32 firmware (PN532 I2C, OLED, LEDs/buzzer, simulated/hw-ready biometric interface, fail-closed HTTP client) |
| `hardware/CIRCUIT_DESIGN.md` | Electrical design, I2C address check, power safety & BoM status |
| `hardware/circuit_design/circuit_schematic.svg` | Visual schematic diagram |
| `hardware/pin_connections/PIN_MAP.md` | Pin mapping table |
| `wokwi/` & `firmware/` | Preserved Wokwi circuit files (`SIM_MODE 1`) & original sketch |
| `CAD/` | Editable `.scad`, Python STL generator, binary `.stl` files & orthographic blueprint PNG |
| `dataset/` | Synthetic CSV datasets (`sample_patients.csv`, `sample_doctors.csv`, `sample_access_logs.csv`) |
| `documentation/` | Audit, Architecture, Workflow, API Docs, Test Plan/Results, Field Visit template, Team Tracker, Feasibility, 32 Technical Q&As |
| `demo/video_script.md` | 2–3 minute HackSprint demonstration script & recording checklist |

---

## Key Documentation Links
- [Project Audit](documentation/PROJECT_AUDIT.md)
- [System Architecture & Diagrams](documentation/ARCHITECTURE.md)
- [Workflows (Scenarios A–F)](documentation/SYSTEM_WORKFLOW.md)
- [API Documentation](documentation/API_DOCUMENTATION.md)
- [Circuit Design](hardware/CIRCUIT_DESIGN.md)
- [CAD & Fabrication Guide](CAD/README.md)
- [Test Plan](documentation/TEST_PLAN.md) & [Actual Test Results](documentation/TEST_RESULTS.md)
- [Field Visit Template](documentation/FIELD_VISIT.md)
- [Team Contribution Tracker](documentation/TEAM_CONTRIBUTION.md)
- [Feasibility & Limitations](documentation/FEASIBILITY_AND_LIMITATIONS.md)
- [32 Technical Q&As & Pitches](documentation/TECHNICAL_QA.md)
