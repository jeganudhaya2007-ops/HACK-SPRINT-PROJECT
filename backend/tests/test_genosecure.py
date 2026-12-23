"""Comprehensive backend, security, RBAC, and Scenario A-F tests for GenoSecure."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["GENOSECURE_DB"] = os.path.join(tempfile.mkdtemp(), "genosecure_test.db")
os.environ["GENOSECURE_DEVICE_KEY"] = "terminal-demo-key"

from fastapi.testclient import TestClient  # noqa: E402
from genosecure.main import app  # noqa: E402

client = TestClient(app)
DEV_H = {"x-device-key": "terminal-demo-key"}


def _login_patient(email="arun@demo.local", password="PatientDemo@123"):
    r = client.post("/api/auth/patient/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _login_doctor(email="priya@demo.local", password="DoctorDemo@123"):
    r = client.post("/api/auth/doctor/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_health_endpoint():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["service"] in ("GeneBridge", "GenoSecure")


def test_patient_registration_and_login():
    r = client.post(
        "/api/auth/patient/register",
        json={
            "full_name": "Test Patient (synthetic)",
            "email": "newpatient@demo.local",
            "password": "StrongPassword!1",
            "card_id": "04AABBCC",
        },
    )
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["role"] == "patient"
    dup = client.post(
        "/api/auth/patient/register",
        json={"full_name": "Dup", "email": "newpatient@demo.local", "password": "StrongPassword!1"},
    )
    assert dup.status_code == 409


def test_invalid_credentials_rejected():
    assert client.post("/api/auth/patient/login", json={"email": "arun@demo.local", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/doctor/login", json={"email": "priya@demo.local", "password": "wrong"}).status_code == 401


def test_rbac_blocks_unauthenticated_and_cross_role_access():
    assert client.get("/api/patient/profile").status_code == 401
    assert client.get("/api/doctor/profile").status_code == 401
    assert client.get("/api/patient/1/summary", params={"doctor_id": 1}).status_code == 401
    assert client.get("/api/log").status_code == 401

    p_tok = _login_patient()
    d_tok = _login_doctor()
    assert client.get("/api/doctor/profile", headers={"Authorization": f"Bearer {p_tok}"}).status_code == 403
    assert client.get("/api/patient/profile", headers={"Authorization": f"Bearer {d_tok}"}).status_code == 403
    # Doctors cannot withdraw a patient's consent
    assert client.post("/api/consent/1/withdraw", headers={"Authorization": f"Bearer {d_tok}"}).status_code == 403


def test_legacy_tap_contract_preserved():
    assert client.post("/api/tap", json={"card_id": "04A1B2C3", "doctor_id": 1}, headers=DEV_H).json()["result"] == "allowed"
    assert client.post("/api/tap", json={"card_id": "04D4E5F6", "doctor_id": 1}, headers=DEV_H).json()["result"] == "expired"
    assert client.post("/api/tap", json={"card_id": "04778899", "doctor_id": 1}, headers=DEV_H).json()["result"] == "denied"
    assert client.post("/api/tap", json={"card_id": "DEADBEEF", "doctor_id": 1}, headers=DEV_H).json()["result"] == "unknown_card"
    assert client.post("/api/tap", json={"card_id": "04A1B2C3", "doctor_id": 1}, headers={"x-device-key": "wrong"}).status_code == 401


def test_replay_nonce_rejected():
    h = {**DEV_H, "x-request-nonce": "nonce-demo-0001"}
    r1 = client.post("/api/tap", json={"card_id": "04A1B2C3", "doctor_id": 1}, headers=h)
    r2 = client.post("/api/tap", json={"card_id": "04A1B2C3", "doctor_id": 1}, headers=h)
    assert r1.status_code == 200
    assert r2.status_code == 409


def test_scenario_a_full_end_to_end_medical_only_least_privilege():
    d_tok = _login_doctor("ravi@demo.local")
    p_tok = _login_patient("karthik@demo.local")

    # Before consent, doctor cannot read records
    assert client.get("/api/doctor/patients/3/records", headers={"Authorization": f"Bearer {d_tok}"}).status_code == 403

    # Step 1: Doctor creates medical-only access request (least privilege)
    req = client.post(
        "/api/doctor/requests",
        json={"patient_id": 3, "scope": "medical", "purpose": "outpatient check", "duration_minutes": 30},
        headers={"Authorization": f"Bearer {d_tok}"},
    )
    assert req.status_code == 200
    req_id = req.json()["request_id"]

    # Step 2: ESP32 verifies NFC + simulated biometric (still awaiting patient consent)
    v1 = client.post(
        "/api/device/verify",
        json={"card_id": "04778899", "doctor_id": 2, "request_id": req_id, "biometric_verified": True, "biometric_mode": "simulated"},
        headers=DEV_H,
    )
    assert v1.status_code == 200 and v1.json()["result"] == "awaiting_consent" and v1.json()["granted"] is False

    # Step 3: Patient approves consent
    dec = client.post(
        f"/api/patient/requests/{req_id}/decision",
        json={"decision": "approve"},
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert dec.status_code == 200 and dec.json()["request_status"] == "granted"

    # Step 4: Doctor fetches records — receives medical_records ONLY, genomic_reports is empty (least privilege!)
    rec = client.get("/api/doctor/patients/3/records", headers={"Authorization": f"Bearer {d_tok}"})
    assert rec.status_code == 200
    data = rec.json()
    assert len(data["medical_records"]) >= 1
    assert data["genomic_reports"] == []
    assert data["scopes_granted"] == ["medical"]

    # Step 5: Patient withdraws consent -> doctor immediately loses access
    w = client.post(f"/api/patient/requests/{req_id}/withdraw", headers={"Authorization": f"Bearer {p_tok}"})
    assert w.status_code == 200
    assert client.get("/api/doctor/patients/3/records", headers={"Authorization": f"Bearer {d_tok}"}).status_code == 403


def test_scenario_b_unknown_nfc_card():
    r = client.post(
        "/api/device/verify",
        json={"card_id": "FFFFFFFF", "doctor_id": 1, "biometric_verified": True, "biometric_mode": "simulated"},
        headers=DEV_H,
    )
    assert r.status_code == 200 and r.json()["granted"] is False and r.json()["result"] == "unknown_card"


def test_scenario_c_fingerprint_mismatch():
    r = client.post(
        "/api/device/verify",
        json={"card_id": "04A1B2C3", "doctor_id": 1, "biometric_verified": False, "biometric_mode": "simulated"},
        headers=DEV_H,
    )
    assert r.status_code == 200 and r.json()["granted"] is False and r.json()["result"] == "biometric_failed"


def test_scenario_d_patient_rejects_consent():
    d_tok = _login_doctor("ravi@demo.local")
    p_tok = _login_patient("meena@demo.local")
    req = client.post(
        "/api/doctor/requests",
        json={"patient_id": 2, "scope": "medical,genomic", "purpose": "review"},
        headers={"Authorization": f"Bearer {d_tok}"},
    )
    req_id = req.json()["request_id"]
    dec = client.post(
        f"/api/patient/requests/{req_id}/decision",
        json={"decision": "reject", "note": "Not authorized"},
        headers={"Authorization": f"Bearer {p_tok}"},
    )
    assert dec.status_code == 200 and dec.json()["consent_status"] == "rejected"
    assert client.get("/api/doctor/patients/2/records", headers={"Authorization": f"Bearer {d_tok}"}).status_code == 403


def test_scenario_e_unauthorized_doctor_blocked():
    unauth_tok = _login_doctor("unauth@demo.local")
    assert client.post(
        "/api/doctor/requests",
        json={"patient_id": 1, "scope": "genomic", "purpose": "unauthorized test"},
        headers={"Authorization": f"Bearer {unauth_tok}"},
    ).status_code == 403
    assert client.get("/api/doctor/patients/1/records", headers={"Authorization": f"Bearer {unauth_tok}"}).status_code == 403
    tap_res = client.post("/api/tap", json={"card_id": "04A1B2C3", "doctor_id": 3}, headers=DEV_H)
    assert tap_res.json()["result"] == "unauthorized_doctor"


def test_scenario_f_simulator_backend_unavailable_fail_closed():
    r = client.post("/api/simulator/run", json={"scenario": "F"})
    assert r.status_code == 200
    data = r.json()
    assert data["simulated"] is True
    assert data["granted"] is False
    assert data["backend_connected"] is False


def test_simulator_all_scenarios_marked_simulated():
    for code in ["A", "B", "C", "D", "E", "F"]:
        r = client.post("/api/simulator/run", json={"scenario": code})
        assert r.status_code == 200 and r.json()["simulated"] is True
    assert client.post("/api/simulator/run", json={"scenario": "A"}).json()["granted"] is True
    assert client.post("/api/simulator/run", json={"scenario": "B"}).json()["granted"] is False
    assert client.post("/api/simulator/run", json={"scenario": "C"}).json()["granted"] is False
    assert client.post("/api/simulator/run", json={"scenario": "D"}).json()["granted"] is False
    assert client.post("/api/simulator/run", json={"scenario": "E"}).json()["granted"] is False


def test_emergency_break_glass_and_audit_log():
    assert client.post("/api/emergency", json={"patient_id": 3, "doctor_id": 1, "reason": "no"}, headers=DEV_H).status_code == 422
    r = client.post("/api/emergency", json={"patient_id": 3, "doctor_id": 1, "reason": "ER unconscious patient"}, headers=DEV_H)
    assert r.status_code == 200
    d_tok = _login_doctor("priya@demo.local")
    assert client.get("/api/doctor/patients/3/records", headers={"Authorization": f"Bearer {d_tok}"}).status_code == 200
    logs = client.get("/api/log", params={"limit": 100}, headers=DEV_H).json()
    assert any(row["result"] == "emergency_granted" for row in logs)


def test_patient_card_deactivate_blocks_tap():
    p_tok = _login_patient("meena@demo.local")
    r = client.post("/api/patient/cards/04D4E5F6/toggle", json={"active": False}, headers={"Authorization": f"Bearer {p_tok}"})
    assert r.status_code == 200
    t = client.post("/api/tap", json={"card_id": "04D4E5F6", "doctor_id": 1}, headers=DEV_H)
    assert t.json()["result"] == "unknown_card"
