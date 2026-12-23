# GenoSecure API Documentation (`API_DOCUMENTATION.md`)

Interactive OpenAPI / Swagger UI is available live at **`http://127.0.0.1:8000/docs`**.

## Authentication Methods
1. **User JWT-style Signed Bearer Token:** `Authorization: Bearer <access_token>` (returned by login/register endpoints, HMAC-SHA256 signed, TTL default 8h).
2. **Edge Device Auth:** `x-device-key: <key>` (optional `x-device-id: ESP32-TERM-01`, optional replay guard `x-request-nonce: <unique-id>`).

## Demo Credentials (Synthetic Only)
- Patient: `arun@demo.local` / `meena@demo.local` / `karthik@demo.local` → `PatientDemo@123`
- Authorized Doctors: `priya@demo.local` / `ravi@demo.local` → `DoctorDemo@123`
- Unauthorized Doctor (Scenario E): `unauth@demo.local` → `DoctorDemo@123`
- Device Key (default env): `terminal-demo-key`

## Endpoint Reference

### System & UI
| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Health check & biometric mode status |
| `GET` | `/` `/patient` `/doctor` `/simulator` | Public | Web portal, dashboards & simulation console |

### Auth
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/auth/patient/register` | Public | Register patient (+ optional NFC card UID) |
| `POST` | `/api/auth/patient/login` | Public | Patient sign-in (returns bearer token) |
| `POST` | `/api/auth/doctor/login` | Public | Doctor sign-in (returns bearer token + `authorized` flag) |
| `GET` | `/api/auth/me` | Bearer | Current authenticated user identity |

### Patient (Role: `patient`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/patient/profile` | Profile + registered NFC cards |
| `GET` | `/api/patient/medical-records` | Patient's synthetic medical records |
| `GET` | `/api/patient/genomic-reports` | Patient's synthetic genomic report refs |
| `GET` | `/api/patient/requests` | Doctor access requests + verification states |
| `POST` | `/api/patient/requests/{id}/decision` | `{decision: "approve" \| "reject"}` |
| `POST` | `/api/patient/requests/{id}/withdraw` | Immediately revoke active consent |
| `POST` | `/api/patient/cards` | Register additional NFC UID |
| `POST` | `/api/patient/cards/{card_id}/toggle` | Activate or deactivate card |
| `GET` | `/api/patient/logs` | Patient-scoped audit trail |
| `GET` | `/api/patient/{id}/summary?doctor_id=X` | Legacy summary contract (now RBAC-protected) |

### Doctor (Role: `doctor`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/doctor/profile` | Doctor profile & authorization status |
| `GET` | `/api/doctor/patients/search?q=` | Non-sensitive directory search only |
| `POST` | `/api/doctor/requests` | Create least-privilege request (`medical`, `genomic`, or both) |
| `GET` | `/api/doctor/requests` | List doctor's requests & live auth states |
| `GET` | `/api/doctor/patients/{id}/records` | **Strictly enforced** scoped record retrieval |
| `GET` | `/api/doctor/logs` | Doctor-scoped audit trail |

### Edge Device & Simulation
| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/tap` | `x-device-key` (+ optional nonce) | Legacy NFC tap contract (`allowed`/`expired`/`denied`/`unknown_card`/`biometric_failed`/`unauthorized_doctor`) |
| `POST` | `/api/device/verify` | `x-device-key` (+ optional nonce) | Full verification pipeline returning step-by-step checks + OLED lines |
| `POST` | `/api/emergency` | `x-device-key` | 30-min emergency break-glass grant (reason ≥ 5 chars) |
| `POST` | `/api/consent/{patient_id}/withdraw` | Owning patient token | Revoke all consents for patient |
| `POST` | `/api/card/{card_id}/deactivate` | Owning patient or device key | Deactivate card UID |
| `GET` | `/api/log` | Bearer or device key | Scoped (user) or full (device) audit logs |
| `POST` | `/api/simulator/run` | Public (demo) | Software simulation for Scenarios A–F (`simulated: true`) |
