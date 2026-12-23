# GenoSecure Dataset Documentation (`dataset/README.md`)

## Dataset Classification (Strict Distinction)

| Category | Status | Details |
|---|---|---|
| **A. Actual Field Visit Observations** | **Not yet collected** | See blank template at `../documentation/FIELD_VISIT.md`. No hospital visits are fabricated. |
| **B. Synthetic Development Datasets** | **Included** | `sample_patients.csv`, `sample_doctors.csv`, `sample_access_logs.csv` — 100% fictional records created purely for testing GenoSecure access control. |
| **C. Publicly Available Reference Datasets** | **None imported** | Genomic variant strings (e.g., `BRCA2 c.5946delT`) are illustrative text labels only; no external patient-level datasets are bundled. |

## Privacy & Safety Statement
- Contains **zero real patient names, emails, phone numbers, biometrics, or clinical reports**.
- NFC card IDs are random 4-byte test hex strings; genomic data is **never** stored on NFC cards.
- Values are marked *"as reported / synthetic"* and are **not** clinical diagnoses.
