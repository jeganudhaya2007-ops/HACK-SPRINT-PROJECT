"""Edge device, legacy /api/tap, audit log, emergency, and software simulation endpoints."""
from contextlib import closing
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException

from . import config
from .db import db, iso, now, write_log
from .schemas import DeviceVerifyRequest, EmergencyRequest, SimulationRunRequest, TapRequest
from .security import check_and_record_nonce, get_optional_user, verify_device_key

router = APIRouter(tags=["Device & Simulation"])


@router.post("/api/tap")
def tap(
    body: TapRequest,
    device_id: str = Depends(verify_device_key),
    x_request_nonce: Optional[str] = Header(None),
):
    """Backward-compatible NFC tap endpoint used by existing ESP32 firmware & tests."""
    card_id = body.card_id.strip().upper()
    with closing(db()) as con:
        check_and_record_nonce(con, x_request_nonce, device_id)

        doc = con.execute("SELECT * FROM doctors WHERE id=?", (body.doctor_id,)).fetchone()
        if not doc or not doc["authorized"]:
            write_log(con, result="unauthorized_doctor", reason="tap rejected", actor_role="device", card_id=card_id, doctor_id=body.doctor_id, device_id=device_id)
            con.commit()
            return {"result": "unauthorized_doctor", "message": "DOCTOR UNAUTH"}

        card = con.execute("SELECT * FROM nfc_cards WHERE card_id=?", (card_id,)).fetchone()
        if not card or not card["active"]:
            write_log(con, result="unknown_card", actor_role="device", card_id=card_id, doctor_id=body.doctor_id, device_id=device_id)
            con.execute(
                "INSERT INTO authentication_records(card_id, doctor_id, device_id, nfc_status, biometric_status, biometric_mode, overall_status, notes, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (card_id, body.doctor_id, device_id, "unknown", "skipped", body.biometric_mode, "denied", "Card not valid", iso(now())),
            )
            con.commit()
            return {"result": "unknown_card", "message": "CARD NOT VALID"}

        pid = card["patient_id"]
        if body.biometric_verified is False:
            write_log(con, result="biometric_failed", reason=f"mode={body.biometric_mode}", actor_role="device", card_id=card_id, patient_id=pid, doctor_id=body.doctor_id, device_id=device_id)
            con.execute(
                "INSERT INTO authentication_records(card_id, patient_id, doctor_id, device_id, nfc_status, biometric_status, biometric_mode, overall_status, notes, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (card_id, pid, body.doctor_id, device_id, "verified", "failed", body.biometric_mode, "denied", "Biometric mismatch", iso(now())),
            )
            con.commit()
            return {"result": "biometric_failed", "message": "BIO FAILED"}

        t = iso(now())
        rows = con.execute(
            "SELECT * FROM access_requests WHERE patient_id=? AND doctor_id=? AND consent_status IN ('approved','expired')",
            (pid, body.doctor_id),
        ).fetchall()
        active = any(r["consent_status"] == "approved" and r["request_status"] == "granted" and r["expires_at"] >= t for r in rows)
        expired = any(r["consent_status"] == "expired" or r["expires_at"] < t for r in rows)

        if active:
            result, msg = "allowed", "ACCESS ALLOWED"
        elif expired:
            result, msg = "expired", "CONSENT EXPIRED"
        else:
            result, msg = "denied", "NO CONSENT"

        bio_status = "verified" if body.biometric_verified is True else "not_provided"
        con.execute(
            "INSERT INTO authentication_records(card_id, patient_id, doctor_id, device_id, nfc_status, biometric_status, biometric_mode, overall_status, notes, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (card_id, pid, body.doctor_id, device_id, "verified", bio_status, body.biometric_mode, result, msg, t),
        )
        write_log(con, result=result, reason=f"bio={bio_status}", actor_role="device", card_id=card_id, patient_id=pid, doctor_id=body.doctor_id, device_id=device_id)
        con.commit()
        return {"result": result, "message": msg, "biometric_mode": body.biometric_mode}


@router.post("/api/device/verify")
def device_verify(
    body: DeviceVerifyRequest,
    device_id: str = Depends(verify_device_key),
    x_request_nonce: Optional[str] = Header(None),
):
    """Full Phase 2 verification pipeline for ESP32 firmware & software simulator."""
    card_id = body.card_id.strip().upper()
    with closing(db()) as con:
        check_and_record_nonce(con, x_request_nonce, device_id)
        t = iso(now())
        checks = {
            "device_authenticated": True,
            "nfc_verified": False,
            "biometric_verified": False,
            "doctor_authorized": False,
            "consent_approved": False,
            "request_valid": False,
        }

        doc = con.execute("SELECT * FROM doctors WHERE id=?", (body.doctor_id,)).fetchone()
        checks["doctor_authorized"] = bool(doc and doc["authorized"])

        card = con.execute("SELECT * FROM nfc_cards WHERE card_id=? AND active=1", (card_id,)).fetchone()
        if not card:
            con.execute(
                "INSERT INTO authentication_records(request_id, card_id, doctor_id, device_id, nfc_status, biometric_status, biometric_mode, overall_status, notes, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (body.request_id, card_id, body.doctor_id, device_id, "unknown", "skipped", body.biometric_mode, "denied", "Unknown NFC card", t),
            )
            write_log(con, result="unknown_card", reason="device_verify", actor_role="device", card_id=card_id, doctor_id=body.doctor_id, device_id=device_id)
            con.commit()
            return {"granted": False, "result": "unknown_card", "oled": ["CARD INVALID", card_id], "checks": checks}

        pid = card["patient_id"]
        checks["nfc_verified"] = True

        if not body.biometric_verified:
            con.execute(
                "INSERT INTO authentication_records(request_id, card_id, patient_id, doctor_id, device_id, nfc_status, biometric_status, biometric_mode, overall_status, notes, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (body.request_id, card_id, pid, body.doctor_id, device_id, "verified", "failed", body.biometric_mode, "denied", "Biometric verification failed", t),
            )
            write_log(con, result="biometric_failed", reason=f"mode={body.biometric_mode}", actor_role="device", card_id=card_id, patient_id=pid, doctor_id=body.doctor_id, device_id=device_id)
            con.commit()
            return {"granted": False, "result": "biometric_failed", "oled": ["BIO FAILED", "ACCESS DENIED"], "checks": checks}

        checks["biometric_verified"] = True

        if not checks["doctor_authorized"]:
            write_log(con, result="unauthorized_doctor", reason="device_verify", actor_role="device", card_id=card_id, patient_id=pid, doctor_id=body.doctor_id, device_id=device_id)
            con.commit()
            return {"granted": False, "result": "unauthorized_doctor", "oled": ["DOCTOR UNAUTH", "ACCESS DENIED"], "checks": checks}

        if body.request_id:
            req = con.execute(
                "SELECT * FROM access_requests WHERE id=? AND patient_id=? AND doctor_id=?",
                (body.request_id, pid, body.doctor_id),
            ).fetchone()
        else:
            req = con.execute(
                "SELECT * FROM access_requests WHERE patient_id=? AND doctor_id=? ORDER BY id DESC LIMIT 1",
                (pid, body.doctor_id),
            ).fetchone()

        if req and req["expires_at"] >= t:
            checks["request_valid"] = True
            con.execute(
                "UPDATE access_requests SET nfc_verified=1, biometric_verified=1, biometric_mode=? WHERE id=?",
                (body.biometric_mode, req["id"]),
            )
            if req["consent_status"] == "approved":
                checks["consent_approved"] = True
                con.execute("UPDATE access_requests SET request_status='granted' WHERE id=?", (req["id"],))
                overall = "allowed"
                oled = ["ACCESS GRANTED", card_id]
                granted = True
            elif req["consent_status"] == "rejected":
                overall = "consent_rejected"
                oled = ["CONSENT REJECT", "ACCESS DENIED"]
                granted = False
            elif req["consent_status"] == "withdrawn":
                overall = "withdrawn"
                oled = ["CONSENT REVOKED", "ACCESS DENIED"]
                granted = False
            else:
                overall = "awaiting_consent"
                oled = ["WAIT CONSENT", f"REQ #{req['id']}"]
                granted = False
        elif req and req["expires_at"] < t:
            overall = "expired"
            oled = ["CONSENT END", "ACCESS DENIED"]
            granted = False
        else:
            overall = "denied"
            oled = ["NO CONSENT", "ACCESS DENIED"]
            granted = False

        con.execute(
            "INSERT INTO authentication_records(request_id, card_id, patient_id, doctor_id, device_id, nfc_status, biometric_status, biometric_mode, overall_status, notes, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (req["id"] if req else None, card_id, pid, body.doctor_id, device_id, "verified", "verified", body.biometric_mode, overall, oled[0], t),
        )
        write_log(con, result=overall, reason=f"device_verify; bio_mode={body.biometric_mode}", actor_role="device", card_id=card_id, patient_id=pid, doctor_id=body.doctor_id, device_id=device_id)
        con.commit()
        return {
            "granted": granted,
            "result": overall,
            "oled": oled,
            "request_id": req["id"] if req else None,
            "biometric_mode": body.biometric_mode,
            "checks": checks,
        }


@router.post("/api/emergency")
def emergency(body: EmergencyRequest, device_id: str = Depends(verify_device_key)):
    with closing(db()) as con:
        exp = iso(now() + timedelta(minutes=config.EMERGENCY_MINUTES))
        con.execute(
            "INSERT INTO emergency_grants(patient_id, doctor_id, reason, expires_at, created_at) VALUES(?,?,?,?,?)",
            (body.patient_id, body.doctor_id, body.reason.strip(), exp, iso(now())),
        )
        write_log(
            con, result="emergency_granted", reason=body.reason.strip(),
            actor_role="device", patient_id=body.patient_id, doctor_id=body.doctor_id, device_id=device_id,
        )
        con.commit()
        return {"expires": exp, "device_id": device_id}


@router.post("/api/consent/{patient_id}/withdraw")
def withdraw_all_patient_consent(patient_id: int, user: Optional[dict] = Depends(get_optional_user)):
    """Protected: only the owning authenticated patient may withdraw consent."""
    if not user or user["role"] != "patient" or user["sub"] != patient_id:
        raise HTTPException(status_code=403, detail="Only the owning patient can withdraw consent")
    with closing(db()) as con:
        con.execute(
            "UPDATE access_requests SET consent_status='withdrawn', request_status='withdrawn', decided_at=? WHERE patient_id=?",
            (iso(now()), patient_id),
        )
        write_log(con, result="consent_withdrawn", reason="all consents withdrawn", actor_role="patient", actor_id=patient_id, patient_id=patient_id)
        con.commit()
        return {"ok": True}


@router.post("/api/card/{card_id}/deactivate")
def deactivate_card(
    card_id: str,
    user: Optional[dict] = Depends(get_optional_user),
    x_device_key: Optional[str] = Header(None),
):
    cid = card_id.strip().upper()
    authorized_by_device = False
    if x_device_key:
        try:
            verify_device_key(x_device_key=x_device_key, x_device_id=None)
            authorized_by_device = True
        except HTTPException:
            pass
    with closing(db()) as con:
        card = con.execute("SELECT * FROM nfc_cards WHERE card_id=?", (cid,)).fetchone()
        if not authorized_by_device and (not user or user["role"] != "patient" or not card or card["patient_id"] != user["sub"]):
            raise HTTPException(status_code=403, detail="Owning patient token or valid device key required")
        con.execute("UPDATE nfc_cards SET active=0 WHERE card_id=?", (cid,))
        write_log(
            con, result="card_deactivated", card_id=cid,
            actor_role="device" if authorized_by_device else "patient",
            actor_id=None if authorized_by_device else user["sub"],
            patient_id=card["patient_id"] if card else None,
        )
        con.commit()
        return {"ok": True, "card_id": cid}


@router.get("/api/log")
def get_log(
    limit: int = 50,
    user: Optional[dict] = Depends(get_optional_user),
    x_device_key: Optional[str] = Header(None),
):
    safe_limit = max(1, min(limit, 200))
    if x_device_key:
        verify_device_key(x_device_key=x_device_key, x_device_id=None)
        with closing(db()) as con:
            return [dict(r) for r in con.execute("SELECT * FROM access_log ORDER BY id DESC LIMIT ?", (safe_limit,))]
    if not user:
        raise HTTPException(status_code=401, detail="Authentication token or x-device-key required")
    with closing(db()) as con:
        if user["role"] == "patient":
            rows = con.execute("SELECT * FROM access_log WHERE patient_id=? ORDER BY id DESC LIMIT ?", (user["sub"], safe_limit)).fetchall()
        else:
            rows = con.execute("SELECT * FROM access_log WHERE doctor_id=? ORDER BY id DESC LIMIT ?", (user["sub"], safe_limit)).fetchall()
        return [dict(r) for r in rows]


@router.post("/api/simulator/run")
def run_simulation(body: SimulationRunRequest):
    """Software simulation runner for Scenarios A–F.

    Clearly labeled as `simulated: true`. Does NOT claim physical hardware execution.
    Scenario F explicitly demonstrates fail-closed behavior (no offline access).
    """
    scenario = body.scenario
    meta = {
        "A": {"title": "Successful Authentication", "card_id": "04A1B2C3", "doctor_id": 1, "biometric_verified": True, "backend_online": True},
        "B": {"title": "Unknown NFC Card", "card_id": "DEADBEEF", "doctor_id": 1, "biometric_verified": True, "backend_online": True},
        "C": {"title": "Fingerprint Mismatch", "card_id": "04A1B2C3", "doctor_id": 1, "biometric_verified": False, "backend_online": True},
        "D": {"title": "Patient Rejects Consent", "card_id": "04778899", "doctor_id": 1, "biometric_verified": True, "backend_online": True},
        "E": {"title": "Unauthorized Doctor", "card_id": "04A1B2C3", "doctor_id": 3, "biometric_verified": True, "backend_online": True},
        "F": {"title": "Backend Unavailable (Fail-Closed)", "card_id": "04A1B2C3", "doctor_id": 1, "biometric_verified": True, "backend_online": False},
    }[scenario]

    if not meta["backend_online"]:
        return {
            "simulated": True,
            "scenario": scenario,
            "title": meta["title"],
            "granted": False,
            "result": "backend_unavailable",
            "backend_connected": False,
            "oled": ["SERVER ERROR", "NO OFFLINE ACCESS"],
            "led": "RED",
            "buzzer": "LONG_BEEP",
            "messages": ["BACKEND UNREACHABLE", "NO OFFLINE ACCESS GRANTED", "ACCESS DENIED"],
            "checks": {
                "device_authenticated": True,
                "nfc_verified": True,
                "biometric_verified": True,
                "doctor_authorized": False,
                "consent_approved": False,
                "backend_connected": False,
            },
        }

    if scenario == "D":
        with closing(db()) as con:
            t = iso(now())
            write_log(con, result="sim_consent_rejected", reason="Scenario D software simulation", actor_role="simulator", card_id="04778899", patient_id=3, doctor_id=1, device_id="SIM-ESP32")
            con.commit()
        return {
            "simulated": True,
            "scenario": "D",
            "title": meta["title"],
            "granted": False,
            "result": "consent_rejected",
            "backend_connected": True,
            "oled": ["CONSENT REJECT", "ACCESS DENIED"],
            "led": "RED",
            "buzzer": "LONG_BEEP",
            "messages": ["NFC VERIFIED", "BIOMETRIC VERIFIED (SIMULATED)", "PATIENT REJECTED CONSENT", "ACCESS DENIED"],
            "checks": {
                "device_authenticated": True,
                "nfc_verified": True,
                "biometric_verified": True,
                "doctor_authorized": True,
                "consent_approved": False,
                "backend_connected": True,
            },
        }

    # Execute actual backend verification logic against real SQLite records
    res = device_verify(
        DeviceVerifyRequest(
            card_id=meta["card_id"],
            doctor_id=meta["doctor_id"],
            biometric_verified=meta["biometric_verified"],
            biometric_mode="simulated",
        ),
        device_id="ESP32-TERM-01",
        x_request_nonce=None,
    )
    checks = {**res["checks"], "backend_connected": True}
    messages = [
        "NFC VERIFIED" if checks["nfc_verified"] else "NFC UNKNOWN / REJECTED",
        "BIOMETRIC VERIFIED (SIMULATED)" if checks["biometric_verified"] else "BIOMETRIC FAILED (SIMULATED)",
        "DOCTOR AUTHORIZED" if checks["doctor_authorized"] else "DOCTOR UNAUTHORIZED",
        "PATIENT CONSENT APPROVED" if checks["consent_approved"] else "PATIENT CONSENT NOT GRANTED",
        "ACCESS GRANTED" if res["granted"] else "ACCESS DENIED",
    ]
    return {
        "simulated": True,
        "scenario": scenario,
        "title": meta["title"],
        "granted": res["granted"],
        "result": res["result"],
        "backend_connected": True,
        "oled": res["oled"],
        "led": "GREEN" if res["granted"] else "RED",
        "buzzer": "SHORT_BEEP" if res["granted"] else "LONG_BEEP",
        "messages": messages,
        "checks": checks,
    }
