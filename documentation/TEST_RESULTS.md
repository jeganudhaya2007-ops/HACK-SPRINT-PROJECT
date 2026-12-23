# GenoSecure Actual Test Results (`TEST_RESULTS.md`)

**Execution Date:** 2026-12-22  
**Environment:** Windows, Python 3.13.7, `pytest 9.2.0`, `fastapi 0.168.4`, `uvicorn 0.58.0`, `httpx 0.29.0`

## 1. Automated Backend, Security & Scenario A–F Tests
Command executed:
```powershell
python -m pytest genebridge/backend/test_app.py genebridge/backend/tests/test_genosecure.py -v
```

**Result:** **27 passed, 0 failed, 1 warning** (`4.21s`)  
*(Warning is an upstream Starlette deprecation notice recommending `httpx2` instead of `httpx`.)*

### Test Breakdown
- **Legacy GeneBridge tests (`test_app.py`):** **12 / 12 PASSED**
  - `test_root`, `test_allowed`, `test_expired`, `test_no_consent`, `test_wrong_doctor_denied`, `test_unknown_card`, `test_bad_device_key_rejected`, `test_summary_needs_consent`, `test_emergency_grant_and_log`, `test_withdraw_blocks_access`, `test_deactivated_card`, `test_every_tap_logged`
- **GenoSecure tests (`tests/test_genosecure.py`):** **15 / 15 PASSED**
  - `test_health_endpoint`
  - `test_patient_registration_and_login`
  - `test_invalid_credentials_rejected`
  - `test_rbac_blocks_unauthenticated_and_cross_role_access`
  - `test_legacy_tap_contract_preserved`
  - `test_replay_nonce_rejected`
  - `test_scenario_a_full_end_to_end_medical_only_least_privilege`
  - `test_scenario_b_unknown_nfc_card`
  - `test_scenario_c_fingerprint_mismatch`
  - `test_scenario_d_patient_rejects_consent`
  - `test_scenario_e_unauthorized_doctor_blocked`
  - `test_scenario_f_simulator_backend_unavailable_fail_closed`
  - `test_simulator_all_scenarios_marked_simulated`
  - `test_emergency_break_glass_and_audit_log`
  - `test_patient_card_deactivate_blocks_tap`

## 2. Live HTTP Route & Simulator Verification
Started `python genebridge/backend/run_genosecure.py` against a clean temporary SQLite database:

| Endpoint | HTTP Status | Result |
|---|---|---|
| `GET /` | `200` | Portal HTML (3,736 bytes) |
| `GET /patient` | `200` | Patient Dashboard HTML (6,058 bytes) |
| `GET /doctor` | `200` | Doctor Dashboard HTML (5,489 bytes) |
| `GET /simulator` | `200` | Simulator Console HTML (3,509 bytes) |
| `GET /docs` | `200` | Swagger UI |
| `GET /static/frontend/shared/styles.css` | `200` | CSS (6,303 bytes) |
| `GET /static/frontend/shared/api.js` | `200` | Shared API JS (1,457 bytes) |
| `GET /static/frontend/patient/patient.js` | `200` | Patient JS (9,680 bytes) |
| `GET /static/frontend/doctor/doctor.js` | `200` | Doctor JS (7,543 bytes) |
| `GET /static/simulation/simulator.js` | `200` | Simulator JS (2,613 bytes) |
| `POST /api/simulator/run` (`A`) | `200` | `granted=True`, `result=allowed`, `simulated=True` |
| `POST /api/simulator/run` (`B`) | `200` | `granted=False`, `result=unknown_card`, `simulated=True` |
| `POST /api/simulator/run` (`C`) | `200` | `granted=False`, `result=biometric_failed`, `simulated=True` |
| `POST /api/simulator/run` (`D`) | `200` | `granted=False`, `result=consent_rejected`, `simulated=True` |
| `POST /api/simulator/run` (`E`) | `200` | `granted=False`, `result=unauthorized_doctor`, `simulated=True` |
| `POST /api/simulator/run` (`F`) | `200` | `granted=False`, `result=backend_unavailable`, `simulated=True` |

## 3. Configuration & Asset Checks
- **JSON validation:** **9 / 9 valid** (`diagram.json`, `scenarios.json`, all `.vscode/*.json`).
- **CAD outputs generated:**
  - `CAD/STL/genosecure_base.stl` (144 triangles)
  - `CAD/STL/genosecure_lid.stl` (108 triangles)
  - `CAD/renders/enclosure_views.png`

## 4. Not Executed Here (Requires Your Hardware / Browser)
- **ESP32 firmware compilation:** Not executed (`arduino-cli` / PlatformIO not installed locally).
- **Physical NFC tap / OLED / LED / buzzer hardware tests:** Not executed (no ESP32 attached).
- **Physical fingerprint verification:** Not implemented (no sensor confirmed in BoM).
- **Wokwi browser simulation:** Files validated; interactive play test must be run by your team in `wokwi.com`.
- **Real hospital field visit:** Not yet collected.
