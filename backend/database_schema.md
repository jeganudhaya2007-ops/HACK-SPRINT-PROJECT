# GenoSecure Database Schema (`database_schema.md`)

Database engine: **SQLite 3** (`backend/genosecure.db`) with `PRAGMA foreign_keys = ON`.  
Legacy prototype DB (`backend/genebridge.db`) is preserved untouched.

## ER Diagram

```mermaid
erDiagram
    PATIENTS ||--o{ NFC_CARDS : owns
    PATIENTS ||--o{ MEDICAL_RECORDS : has
    PATIENTS ||--o{ GENOMIC_REPORTS : has
    PATIENTS ||--o{ ACCESS_REQUESTS : controls
    DOCTORS  ||--o{ ACCESS_REQUESTS : requests
    PATIENTS ||--o{ EMERGENCY_GRANTS : subject_of
    DOCTORS  ||--o{ EMERGENCY_GRANTS : granted_to
    ACCESS_REQUESTS ||--o{ AUTHENTICATION_RECORDS : verified_by
    DEVICES  ||--o{ AUTHENTICATION_RECORDS : performs
    DEVICES  ||--o{ USED_NONCES : tracks

    PATIENTS {
        int id PK
        text full_name
        text email UK
        text password_hash "scrypt salted"
        text phone
        text dob
        text created_at
    }
    DOCTORS {
        int id PK
        text full_name
        text email UK
        text password_hash "scrypt salted"
        text specialization
        text hospital
        text license_no
        int authorized "1=yes, 0=blocked"
        text created_at
    }
    NFC_CARDS {
        text card_id PK "random UID only"
        int patient_id FK
        int active
        text label
        text issued_at
    }
    DEVICES {
        text device_id PK
        text label
        text key_hash "SHA-256"
        int active
        text last_seen_at
        text created_at
    }
    ACCESS_REQUESTS {
        int id PK
        int patient_id FK
        int doctor_id FK
        text scope "medical | genomic | both"
        text purpose
        int nfc_verified
        int biometric_verified
        text biometric_mode "simulated | hardware"
        text consent_status
        text request_status
        text created_at
        text expires_at
        text decided_at
    }
    AUTHENTICATION_RECORDS {
        int id PK
        int request_id FK
        text card_id
        int patient_id
        int doctor_id
        text device_id
        text nfc_status
        text biometric_status
        text biometric_mode
        text overall_status
        text notes
        text created_at
    }
    MEDICAL_RECORDS {
        int id PK
        int patient_id FK
        text title
        text category
        text summary
        text recorded_date
        text review_status
    }
    GENOMIC_REPORTS {
        int id PK
        int patient_id FK
        text report_ref
        text gene
        text variant
        text classification
        text verification_status
        text summary_note
        text created_at
    }
    EMERGENCY_GRANTS {
        int id PK
        int patient_id FK
        int doctor_id FK
        text reason
        text expires_at
        text created_at
    }
    USED_NONCES {
        text nonce PK
        text device_id
        text created_at
    }
    ACCESS_LOG {
        int id PK
        text ts
        text actor_role
        int actor_id
        text card_id
        int patient_id
        int doctor_id
        text device_id
        text result
        text reason
    }
```

## Privacy & Security Rules
- **No genomic data** is stored in `nfc_cards`.
- **No raw fingerprint images or biometric templates** are stored in any table — only verification status and mode (`simulated` / `hardware`).
- **Passwords** are stored exclusively as salted `scrypt` hashes.
- **Device keys** are stored as SHA-256 hashes and verified with `secrets.compare_digest`.
- **All patient data in the repo is 100% synthetic/fictional.**
