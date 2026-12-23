"""Relational SQLite database initialization and synthetic seed data for GenoSecure."""
import hashlib
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from . import config


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def db() -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(config.DB_PATH))
    if parent:
        os.makedirs(parent, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def write_log(
    con: sqlite3.Connection,
    *,
    result: str,
    reason: str = "",
    actor_role: str = "system",
    actor_id=None,
    card_id: str = "",
    patient_id=None,
    doctor_id=None,
    device_id: str = "",
) -> None:
    con.execute(
        """
        INSERT INTO access_log(ts, actor_role, actor_id, card_id, patient_id, doctor_id, device_id, result, reason)
        VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (iso(now()), actor_role, actor_id, card_id, patient_id, doctor_id, device_id, result, reason),
    )


def _seed_hash(password: str) -> str:
    """Hash seed passwords using scrypt (matches security.verify_password)."""
    import secrets

    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def init_db(seed: bool = True) -> None:
    with closing(db()) as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                phone TEXT DEFAULT '',
                dob TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                specialization TEXT DEFAULT '',
                hospital TEXT DEFAULT '',
                license_no TEXT DEFAULT '',
                authorized INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS nfc_cards (
                card_id TEXT PRIMARY KEY,
                patient_id INTEGER NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                label TEXT DEFAULT 'Primary Card',
                issued_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS devices (
                device_id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                key_hash TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                last_seen_at TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS access_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                scope TEXT NOT NULL DEFAULT 'medical,genomic',
                purpose TEXT NOT NULL DEFAULT 'consultation',
                nfc_verified INTEGER NOT NULL DEFAULT 0,
                biometric_verified INTEGER NOT NULL DEFAULT 0,
                biometric_mode TEXT NOT NULL DEFAULT 'simulated',
                consent_status TEXT NOT NULL DEFAULT 'pending',
                request_status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                decided_at TEXT DEFAULT '',
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                FOREIGN KEY(doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS authentication_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER,
                card_id TEXT DEFAULT '',
                patient_id INTEGER,
                doctor_id INTEGER,
                device_id TEXT DEFAULT '',
                nfc_status TEXT NOT NULL,
                biometric_status TEXT NOT NULL,
                biometric_mode TEXT NOT NULL DEFAULT 'simulated',
                overall_status TEXT NOT NULL,
                notes TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY(request_id) REFERENCES access_requests(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS medical_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                summary TEXT NOT NULL,
                recorded_date TEXT NOT NULL,
                review_status TEXT NOT NULL DEFAULT 'clinician_reviewed',
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS genomic_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                report_ref TEXT NOT NULL,
                gene TEXT NOT NULL,
                variant TEXT NOT NULL,
                classification TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'extracted',
                summary_note TEXT DEFAULT 'Values are as reported in the synthetic document. Not a clinical diagnosis.',
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS emergency_grants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                FOREIGN KEY(doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS used_nonces (
                nonce TEXT PRIMARY KEY,
                device_id TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS access_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                actor_role TEXT DEFAULT 'system',
                actor_id INTEGER,
                card_id TEXT DEFAULT '',
                patient_id INTEGER,
                doctor_id INTEGER,
                device_id TEXT DEFAULT '',
                result TEXT NOT NULL,
                reason TEXT DEFAULT ''
            );
            """
        )

        if seed and not con.execute("SELECT 1 FROM patients LIMIT 1").fetchone():
            t = now()
            ts = iso(t)
            p_hash = _seed_hash("PatientDemo@123")
            d_hash = _seed_hash("DoctorDemo@123")
            key_hash = hashlib.sha256(config.DEVICE_KEY.encode("utf-8")).hexdigest()

            con.executemany(
                "INSERT INTO patients(id, full_name, email, password_hash, phone, dob, created_at) VALUES(?,?,?,?,?,?,?)",
                [
                    (1, "Arun (fictional)", "arun@demo.local", p_hash, "90000-00001", "1998-04-12", ts),
                    (2, "Meena (fictional)", "meena@demo.local", p_hash, "90000-00002", "1995-09-21", ts),
                    (3, "Karthik (fictional)", "karthik@demo.local", p_hash, "90000-00003", "2001-01-30", ts),
                ],
            )
            con.executemany(
                "INSERT INTO doctors(id, full_name, email, password_hash, specialization, hospital, license_no, authorized, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                [
                    (1, "Dr. Priya (fictional)", "priya@demo.local", d_hash, "Clinical Genetics", "Demo General Hospital", "LIC-DEMO-101", 1, ts),
                    (2, "Dr. Ravi (fictional)", "ravi@demo.local", d_hash, "General Medicine", "Demo General Hospital", "LIC-DEMO-102", 1, ts),
                    (3, "Dr. Vikram (unauthorized demo)", "unauth@demo.local", d_hash, "External Visitor", "Unverified Clinic", "LIC-DEMO-999", 0, ts),
                ],
            )
            con.executemany(
                "INSERT INTO nfc_cards(card_id, patient_id, active, label, issued_at) VALUES(?,?,?,?,?)",
                [
                    ("04A1B2C3", 1, 1, "Arun Demo Card (allowed)", ts),
                    ("04D4E5F6", 2, 1, "Meena Demo Card (expired)", ts),
                    ("04778899", 3, 1, "Karthik Demo Card (no consent)", ts),
                ],
            )
            con.execute(
                "INSERT INTO devices(device_id, label, key_hash, active, created_at) VALUES(?,?,?,?,?)",
                ("ESP32-TERM-01", "Primary Clinic Edge Terminal (PN532)", key_hash, 1, ts),
            )
            # Pre-seeded consent/request rows mirror the original Phase 2 prototype behavior:
            # Patient 1 (Arun) -> Dr. Priya: active & approved
            # Patient 2 (Meena) -> Dr. Priya: expired
            # Patient 3 (Karthik) -> Dr. Priya: no consent
            con.executemany(
                """
                INSERT INTO access_requests(
                    id, patient_id, doctor_id, scope, purpose,
                    nfc_verified, biometric_verified, biometric_mode,
                    consent_status, request_status, created_at, expires_at, decided_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                [
                    (1, 1, 1, "medical,genomic", "consultation", 1, 1, "simulated", "approved", "granted",
                     iso(t - timedelta(hours=1)), iso(t + timedelta(days=1)), iso(t - timedelta(minutes=50))),
                    (2, 2, 1, "medical,genomic", "follow-up review", 1, 1, "simulated", "expired", "expired",
                     iso(t - timedelta(days=2)), iso(t - timedelta(days=1)), iso(t - timedelta(days=2))),
                ],
            )
            con.executemany(
                "INSERT INTO medical_records(patient_id, title, category, summary, recorded_date, review_status) VALUES(?,?,?,?,?,?)",
                [
                    (1, "Annual Health Checkup", "General", "Synthetic routine vitals within reference range; no acute findings.", "2026-10-12", "clinician_reviewed"),
                    (1, "Family History Note", "Genetics Referral", "Referred for hereditary cancer screening review (synthetic data).", "2026-11-01", "patient_confirmed"),
                    (2, "Lipid Profile Summary", "Lab", "Synthetic baseline lab summary recorded during annual review.", "2026-08-19", "clinician_reviewed"),
                    (3, "Medication History", "General", "No known drug allergies recorded (synthetic entry).", "2026-09-05", "patient_confirmed"),
                ],
            )
            con.executemany(
                "INSERT INTO genomic_reports(patient_id, report_ref, gene, variant, classification, verification_status, created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                [
                    (1, "GEN-SYN-0001", "BRCA2", "c.5946delT", "Pathogenic (as reported)", "clinician_reviewed", ts),
                    (1, "GEN-SYN-0002", "BRCA1", "c.68_69delAG", "Reference Example (synthetic)", "patient_confirmed", ts),
                    (2, "GEN-SYN-0003", "LDLR", "c.1285G>A", "Uncertain Significance (synthetic)", "extracted", ts),
                    (3, "GEN-SYN-0004", "CYP2C19", "*2/*2", "Poor Metabolizer (synthetic)", "extracted", ts),
                ],
            )
            write_log(
                con,
                result="system_seeded",
                reason="Initialized synthetic demo dataset (no real patient data)",
                actor_role="system",
            )
        con.commit()
