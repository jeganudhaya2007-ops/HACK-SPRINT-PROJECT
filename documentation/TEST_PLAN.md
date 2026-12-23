# GenoSecure Test Plan (`TEST_PLAN.md`)

## 1. Backend & Legacy Compatibility Tests (`backend/test_app.py`)
- Root health endpoint returns `200`.
- Legacy `POST /api/tap`: allowed (`04A1B2C3`), expired (`04D4E5F6`), denied (`04778899`), wrong doctor, unknown card (`DEADBEEF`), bad/missing `x-device-key`.
- Summary requires consent (`403` vs `200`).
- Emergency break-glass enforces minimum reason length (`422`), grants access, logs event.
- Withdraw blocks access; deactivated card rejected; every tap logged.

## 2. Security, RBAC & Scenario A–F Tests (`backend/tests/test_genosecure.py`)
- Patient registration (unique email & card UID enforcement) and login.
- Invalid credentials rejected (`401`).
- RBAC rejects unauthenticated requests (`401`) and cross-role actions (`403`).
- Replay-nonce rejection (`409 Conflict` when same `x-request-nonce` reused).
- **Scenario A:** Full flow (doctor request `medical` only → ESP32 verify NFC+bio → awaiting consent → patient approves → doctor gets medical ONLY, genomic withheld → patient withdraws → doctor blocked `403`).
- **Scenario B:** Unknown NFC card rejected.
- **Scenario C:** Fingerprint mismatch rejected (`biometric_failed`).
- **Scenario D:** Patient rejects consent (`consent_rejected`, records blocked).
- **Scenario E:** Unauthorized doctor blocked from requesting, reading, and tapping (`403` / `unauthorized_doctor`).
- **Scenario F:** Backend unavailable simulation fails closed (`granted: false`, no offline access).
- Simulator output explicitly labeled `simulated: true`.
- Emergency break-glass + full device audit log check.
- Patient card deactivation blocks tap.

## 3. Manual UI & Hardware Tests (Execute Before Evaluation)
- **Patient Dashboard (`/patient`):** Register, login, approve/reject/withdraw request, toggle NFC card, inspect audit history.
- **Doctor Dashboard (`/doctor`):** Login as authorized vs unauthorized doctor, search directory, create scoped request, verify records hidden until granted.
- **Simulator Console (`/simulator`):** Click A–F buttons and confirm OLED, LEDs, buzzer, check table, and log output.
- **Wokwi Browser Run:** Press Play, click blue button 3×, capture real screenshots.
- **Physical Hardware:** Follow `../hardware/hardware_documentation/HARDWARE_TESTING.md` once ESP32 + PN532 are wired.
