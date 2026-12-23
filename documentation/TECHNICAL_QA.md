# Technical Evaluation Q&A & Pitches (`TECHNICAL_QA.md`)

## Ready-to-Use Pitches

### 30-Second Introduction
> "GenoSecure is a biometric- and NFC-authenticated edge device system that protects sensitive patient genomic records. Instead of storing medical data on cards or letting doctors pull files freely, our ESP32 terminal reads only a random NFC card ID, verifies identity status, and sends it to a FastAPI backend that checks doctor authorization and explicit patient consent before granting time-limited, auditable access."

### 1-Minute Technical Explanation
> "Patients' genomic records are highly sensitive and often shared insecurely. GenoSecure separates identity from data: the NFC card carries only a random UID, never genomic data. An ESP32 reads the UID (PN532 over I2C), displays status on an SSD1306 OLED, and communicates with our Python FastAPI backend using device-key authentication and replay-protection nonces. On the backend, SQLite stores patient accounts with salted `scrypt` password hashes, doctor authorization flags, scoped consent requests (`medical` vs `genomic`), and an audit log. Doctors use `/doctor` to request access; patients own the decision on `/patient`. Every check must pass — otherwise access is denied and logged."

### 3-Minute Complete Walkthrough Outline
1. **Problem (25 s):** Genomic records are lifelong, sensitive, and hard to share safely.
2. **Architecture (35 s):** Show `ARCHITECTURE.md` — Card → ESP32 → FastAPI → SQLite → Patient/Doctor dashboards.
3. **Live Demo — Scenario A (45 s):** Doctor requests `medical` only → simulated NFC + biometric verify → Patient approves → Doctor views ONLY medical records (least privilege).
4. **Live Demo — Failure Modes (35 s):** Run Scenarios B–F in `/simulator` (unknown card, biometric mismatch, rejected consent, unauthorized doctor, backend outage fail-closed).
5. **Hardware & CAD (25 s):** Show `circuit_schematic.svg`, Wokwi diagram, and `CAD/renders/enclosure_views.png` (honestly note fingerprint sensor is simulated/hardware-ready in Phase 2).
6. **Testing & Next Steps (15 s):** 27 automated tests passing; next step is physical fingerprint sensor + HTTPS/TLS + PostgreSQL.

---

## 32 Technical Questions & Concise Answers

1. **What problem does GenoSecure solve?**  
   Unauthorized or overly broad access to sensitive genomic and medical records by enforcing multi-factor verification and explicit patient consent before every read.
2. **What is the core innovation?**  
   Combining an NFC edge terminal, biometric verification interface, least-privilege scoped consent (`medical` vs `genomic`), backend RBAC, and immutable-style audit logging in one patient-owned workflow.
3. **Why is this NOT an AI diagnosis chatbot?**  
   GenoSecure is a cybersecurity and healthcare access-control platform. It reports stored genomic fields *"as reported"* without diagnosing disease.
4. **What is stored on the NFC card?**  
   Only a random UID (e.g., `04A1B2C3`). No genomic reports, names, or diagnoses are ever written to the card.
5. **What happens if a patient loses their NFC card?**  
   No data leaks from the card itself, and the patient can deactivate the UID instantly on `/patient` (verified by automated test).
6. **RFID vs. NFC — why NFC?**  
   NFC operates at 13.56 MHz with very short range (a few cm), reducing accidental or remote skimming compared to longer-range UHF RFID.
7. **Which NFC reader is used in your design?**  
   `PN532` over I2C (`GPIO21`/`GPIO22`, address `0x24`), evidenced in `genebridge.ino`. Physical board verification is confirmed during lab assembly.
8. **Why ESP32 instead of Arduino Uno?**  
   ESP32 includes built-in Wi-Fi, dual-core 32-bit processing, enough RAM for JSON/HTTP libraries, and multiple hardware serial/I2C interfaces at low cost.
9. **What is I2C and how do OLED and PN532 share the bus?**  
   I2C uses two wires (`SDA=GPIO21`, `SCL=GPIO22`) with unique device addresses. OLED uses `0x3C` and PN532 uses `0x24`, so there is no address conflict.
10. **What is the difference between I2C, SPI, and UART?**  
    I2C: 2-wire addressed bus (multiple slow peripherals). SPI: 4-wire high-speed bus with chip-select pins. UART: 2-wire point-to-point serial (`TX`/`RX`), typically used by fingerprint sensors (e.g., R307/AS608).
11. **Is fingerprint authentication physical right now?**  
    No. No physical fingerprint sensor was present in the BoM/files, so Phase 2 implements a **simulated / hardware-ready interface** (`FINGERPRINT_HW=0`) and never stores raw fingerprint images.
12. **Why not store raw fingerprint images in the database?**  
    Unlike passwords, compromised biometrics cannot be reset. GenoSecure stores only verification status (`verified`/`failed`) and mode (`simulated`/`hardware`).
13. **Why FastAPI for the backend?**  
    Fast, automatic Pydantic input validation, auto-generated Swagger docs (`/docs`), clean dependency injection for RBAC, and easy Python maintenance.
14. **What is a REST API?**  
    A stateless HTTP interface using standard verbs (`GET`, `POST`) and JSON payloads to exchange data between the ESP32, dashboards, and backend.
15. **Authentication vs. Authorization?**  
    *Authentication* proves who you are (login password, NFC UID, biometric check, device key). *Authorization* decides what you may access (doctor authorized flag, patient consent, scope, expiry).
16. **How are passwords protected?**  
    Salted `scrypt` key derivation (memory-hard hash via Python stdlib `hashlib.scrypt`) compared in constant time with `hmac.compare_digest`.
17. **How are user sessions protected?**  
    HMAC-SHA256 signed bearer tokens with `sub`, `role`, `iat`, `exp`, and unique `jti`. Cross-role requests return `403`.
18. **How is the ESP32 authenticated?**  
    Via `x-device-key` (stored as SHA-256 hash in the `devices` table, checked using `secrets.compare_digest`) plus optional `x-device-id`.
19. **How do you prevent replay attacks?**  
    Optional `x-request-nonce` header stored in `used_nonces`. Reusing a nonce is rejected with `409 Conflict` and logged as `replay_rejected`.
20. **What is Role-Based Access Control (RBAC)?**  
    Endpoints enforce role dependencies (`require_patient`, `require_doctor`). Doctors cannot approve or withdraw consent; patients own those actions.
21. **What is least-privilege access in GenoSecure?**  
    A doctor can request `medical` only, `genomic` only, or both. When `medical` only is approved, `/api/doctor/patients/{id}/records` returns an empty `genomic_reports` list.
22. **Why is genomic data uniquely sensitive?**  
    It is permanent, uniquely identifies an individual, and also reveals health risks relevant to biological relatives.
23. **How does the database prevent orphaned records?**  
    Normalized SQLite schema with `PRAGMA foreign_keys = ON`, linking cards, medical records, genomic reports, and access requests to `patients(id)`.
24. **What happens during a network or backend outage (Scenario F)?**  
    Fail-closed design: the ESP32 shows `SERVER ERROR` / `NO OFFLINE ACCESS`, lights the red LED, and grants zero offline access.
25. **Why is the emergency break-glass endpoint needed?**  
    For unconscious ER patients who cannot tap/approve; requires device authentication, mandatory reason (≥ 5 chars), expires in 30 minutes, and logs an auditable `emergency_granted` event.
26. **What is edge computing's role here?**  
    The ESP32 handles real-time card reading, OLED state feedback, LEDs/buzzer alerts, and timeout handling locally before communicating compact UID/status JSON to the backend.
27. **How is the software simulation different from real hardware?**  
    `/simulator` executes the real FastAPI policy engine using clearly labeled *simulated* NFC/biometric inputs. Real physical NFC requires flashing `genosecure_main.ino` (`SIM_MODE 0`) to ESP32 + PN532.
28. **Why use a non-metallic enclosure (PLA/PETG)?**  
    Metal blocks the 13.56 MHz RF magnetic field required for the PN532 reader to detect NFC cards through the lid.
29. **What is your dataset strategy?**  
    100% synthetic CSV datasets (`dataset/*.csv`) clearly separated from real field visits (`documentation/FIELD_VISIT.md` template — no fabricated visits).
30. **What are the current limitations?**  
    HTTP on local LAN (needs HTTPS/TLS in production), simulated biometric interface until hardware sensor confirmed, SQLite for single-node prototype, and synthetic data only.
31. **How would GenoSecure scale to multiple hospitals?**  
    Move SQLite to PostgreSQL, terminate TLS via reverse proxy/API gateway, add per-device client certificates (mTLS), and integrate FHIR-standard health record APIs.
32. **How do you verify your prototype actually works?**  
    27 automated pytest tests cover legacy `/api/tap`, RBAC, `scrypt` login, replay rejection, least-privilege scope filtering, Scenarios A–F, emergency grants, and card deactivation — all executed locally.
