# GenoSecure System Architecture (`ARCHITECTURE.md`)

## 1. High-Level System Architecture

```mermaid
flowchart TD
    P["Patient (NFC Card UID + Biometric* + Consent)"]
    D["Doctor (Web Dashboard)"]
    E["ESP32 Edge Device<br/>(PN532 I2C, OLED 0x3C, LEDs, Buzzer)"]
    API["Python FastAPI Backend<br/>(Auth, RBAC, Device Auth, Consent Engine)"]
    DB[("SQLite Database<br/>(Patients, Doctors, Cards, Devices,<br/>Requests, Records, Genomic Reports, Logs)")]
    PD["Patient Dashboard (/patient)"]
    DD["Doctor Dashboard (/doctor)"]
    SIM["Software Simulator (/simulator)"]

    P -->|"Tap NFC UID + Bio*"| E
    P <-->|"Approve / Reject / Withdraw"| PD
    E -->|"POST /api/device/verify<br/>(x-device-key + nonce)"| API
    PD <-->|"Bearer Token (RBAC)"| API
    DD <-->|"Bearer Token (RBAC)"| API
    SIM -->|"POST /api/simulator/run<br/>[SIMULATED INPUTS]"| API
    D <--> DD
    API <--> DB
```

*\*Biometric verification is currently a simulated / hardware-ready interface (no physical fingerprint sensor confirmed in BoM).*

## 2. Data Flow Diagram (DFD)

```mermaid
flowchart LR
    Card["NFC Card<br/>(UID only)"] --> Edge["ESP32<br/>Edge Device"]
    Edge -->|"UID + Bio status + Device Key + Nonce"| Auth["Device Auth &<br/>Replay Guard"]
    Auth --> Policy["Policy Engine<br/>(Doctor Auth + Consent + Scope + Expiry)"]
    Policy -->|"Granted (filtered scope)"| Rec["Medical / Genomic<br/>Records"]
    Policy -->|"Every decision"| Log["Immutable-style<br/>Access Log"]
    Rec --> DocUI["Doctor Dashboard"]
    Log --> PatUI["Patient Dashboard"]
```

## 3. Hardware–Software Integration Diagram

```mermaid
flowchart LR
    subgraph Hardware ["Edge Hardware (ESP32)"]
        PN["PN532 NFC (I2C 0x24)"]
        OLED["SSD1306 OLED (I2C 0x3C)"]
        FP["Fingerprint Interface* (TBD)"]
        IND["Green/Red LEDs + Buzzer"]
        ESP["ESP32 DevKit v1"]
        PN --> ESP
        FP -.-> ESP
        ESP --> OLED
        ESP --> IND
    end
    subgraph Backend ["FastAPI Server (Port 8000)"]
        DEV["/api/device/verify & /api/tap"]
        AUTH["/api/auth/*"]
        PAT["/api/patient/*"]
        DOC["/api/doctor/*"]
        DB2[("genosecure.db")]
        DEV --> DB2
        AUTH --> DB2
        PAT --> DB2
        DOC --> DB2
    end
    ESP -->|"Wi-Fi HTTP POST (LAN prototype)"| DEV
```

## 4. Simple Component Explanation
- **NFC Card:** Holds only a random identifier (UID) — if lost, it contains zero genomic data and can be deactivated immediately by the patient.
- **ESP32 Edge Device:** Reads the card UID, displays live progress on the OLED, signals pass/fail via LEDs & buzzer, and fails closed (denies access) if Wi-Fi/server is unreachable.
- **FastAPI Backend:** The single decision-maker. Verifies device identity, replay nonce, NFC mapping, biometric status, doctor authorization, patient consent, expiry, and scope before releasing records.
- **Patient Dashboard (`/patient`):** Gives the patient complete ownership over consent approvals, rejections, withdrawals, card deactivation, and access logs.
- **Doctor Dashboard (`/doctor`):** Allows authorized doctors to request only needed scopes (`medical` and/or `genomic`) and view records strictly after full verification.
- **Simulation Console (`/simulator`):** Demonstrates Scenarios A–F against real backend logic with clearly labeled simulated edge inputs.
