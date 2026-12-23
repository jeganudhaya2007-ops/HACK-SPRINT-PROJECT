# GenoSecure Authentication & Consent Workflows (`SYSTEM_WORKFLOW.md`)

## 1. Scenario A — Successful End-to-End Authentication

```mermaid
sequenceDiagram
    participant Doc as Doctor Dashboard
    participant API as FastAPI Backend
    participant ESP as ESP32 Edge Device
    participant Pat as Patient Dashboard

    Doc->>API: POST /api/doctor/requests (scope=medical,genomic)
    API-->>Doc: request_id (status=pending)
    ESP->>API: POST /api/device/verify (card_id, bio_verified=true*, key, nonce)
    API->>API: Verify device key, nonce, NFC UID, bio status, doctor auth
    API-->>ESP: awaiting_consent (if consent pending)
    Pat->>API: POST /api/patient/requests/{id}/decision (approve)
    API-->>Pat: consent=approved, status=granted
    Doc->>API: GET /api/doctor/patients/{id}/records
    API->>API: Re-check all flags + expiry + scope filter
    API-->>Doc: Permitted records only + audit log entry
```

## 2. Failure Scenarios (B–F)

| Scenario | Trigger | Backend Decision | Edge OLED / LED | Records Exposed? |
|---|---|---|---|---|
| **B: Unknown NFC** | Unregistered or deactivated UID (`DEADBEEF`) | `unknown_card` | `CARD INVALID` / Red | **No** |
| **C: Biometric Mismatch** | `biometric_verified = false` | `biometric_failed` | `BIO FAILED` / Red | **No** |
| **D: Consent Rejected** | Patient clicks **Reject** | `consent_rejected` | `CONSENT REJECT` / Red | **No** |
| **E: Unauthorized Doctor** | `doctors.authorized = 0` (`unauth@demo.local`) | `unauthorized_doctor` (`403`) | `DOCTOR UNAUTH` / Red | **No** |
| **F: Backend Unavailable** | Network/server unreachable | Fail-closed (no offline cache) | `SERVER ERROR` / Red | **No** |

## 3. Consent Lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: Doctor creates request
    pending --> approved: Patient clicks Approve
    pending --> rejected: Patient clicks Reject
    pending --> expired: TTL elapsed
    approved --> granted: NFC + Biometric verified
    granted --> withdrawn: Patient withdraws
    granted --> expired: Validity window elapsed
```
