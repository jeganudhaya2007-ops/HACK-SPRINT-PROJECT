"""Patient-owned routes: profile, records, genomic reports, consent decisions, cards, audit logs."""
from contextlib import closing
from sqlite3 import IntegrityError

from fastapi import APIRouter, Depends, HTTPException

from .db import db, iso, now, write_log
from .schemas import CardAdd, CardToggle, ConsentDecision
from .security import get_current_user, require_patient

router = APIRouter(prefix="/api/patient", tags=["Patient"])


@router.get("/profile")
def get_profile(user: dict = Depends(require_patient)):
    with closing(db()) as con:
        row = con.execute(
            "SELECT id, full_name, email, phone, dob, created_at FROM patients WHERE id=?",
            (user["sub"],),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Patient not found")
        cards = [dict(r) for r in con.execute("SELECT card_id, active, label, issued_at FROM nfc_cards WHERE patient_id=?", (user["sub"],))]
        return {**dict(row), "cards": cards}


@router.get("/medical-records")
def get_medical_records(user: dict = Depends(require_patient)):
    with closing(db()) as con:
        rows = con.execute(
            "SELECT id, title, category, summary, recorded_date, review_status FROM medical_records WHERE patient_id=? ORDER BY recorded_date DESC",
            (user["sub"],),
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/genomic-reports")
def get_genomic_reports(user: dict = Depends(require_patient)):
    with closing(db()) as con:
        rows = con.execute(
            "SELECT id, report_ref, gene, variant, classification, verification_status, summary_note, created_at "
            "FROM genomic_reports WHERE patient_id=? ORDER BY id DESC",
            (user["sub"],),
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/requests")
def list_requests(user: dict = Depends(require_patient)):
    with closing(db()) as con:
        t = iso(now())
        # Auto-mark expired pending/granted requests
        con.execute(
            "UPDATE access_requests SET consent_status='expired', request_status='expired' "
            "WHERE patient_id=? AND expires_at < ? AND request_status IN ('pending','granted')",
            (user["sub"], t),
        )
        con.commit()
        rows = con.execute(
            """
            SELECT r.*, d.full_name AS doctor_name, d.specialization, d.hospital, d.authorized AS doctor_authorized
            FROM access_requests r
            JOIN doctors d ON d.id = r.doctor_id
            WHERE r.patient_id=?
            ORDER BY r.id DESC
            """,
            (user["sub"],),
        ).fetchall()
        return [dict(r) for r in rows]


@router.post("/requests/{request_id}/decision")
def decide_request(request_id: int, body: ConsentDecision, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        req = con.execute(
            "SELECT r.*, d.authorized AS doctor_authorized FROM access_requests r "
            "JOIN doctors d ON d.id = r.doctor_id WHERE r.id=? AND r.patient_id=?",
            (request_id, user["sub"]),
        ).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="Access request not found")
        t = iso(now())
        if req["expires_at"] < t:
            con.execute("UPDATE access_requests SET consent_status='expired', request_status='expired' WHERE id=?", (request_id,))
            con.commit()
            raise HTTPException(status_code=409, detail="Access request has expired")
        if req["consent_status"] in ("rejected", "withdrawn"):
            raise HTTPException(status_code=409, detail=f"Request is already {req['consent_status']}")

        if body.decision == "reject":
            con.execute(
                "UPDATE access_requests SET consent_status='rejected', request_status='denied', decided_at=? WHERE id=?",
                (t, request_id),
            )
            write_log(
                con, result="consent_rejected", reason=body.note or "Rejected by patient",
                actor_role="patient", actor_id=user["sub"], patient_id=user["sub"], doctor_id=req["doctor_id"],
            )
            con.commit()
            return {"request_id": request_id, "consent_status": "rejected", "request_status": "denied"}

        # Approval requires authorized doctor; grant becomes 'granted' only when NFC + biometric are also verified
        if not req["doctor_authorized"]:
            con.execute(
                "UPDATE access_requests SET consent_status='rejected', request_status='denied', decided_at=? WHERE id=?",
                (t, request_id),
            )
            write_log(
                con, result="unauthorized_doctor", reason="Cannot approve unauthorized doctor",
                actor_role="patient", actor_id=user["sub"], patient_id=user["sub"], doctor_id=req["doctor_id"],
            )
            con.commit()
            raise HTTPException(status_code=403, detail="Doctor is not authorized to receive access")

        next_status = "granted" if (req["nfc_verified"] and req["biometric_verified"]) else "pending"
        con.execute(
            "UPDATE access_requests SET consent_status='approved', request_status=?, decided_at=? WHERE id=?",
            (next_status, t, request_id),
        )
        write_log(
            con, result="consent_approved",
            reason=f"status={next_status}; nfc={req['nfc_verified']}; bio={req['biometric_verified']}",
            actor_role="patient", actor_id=user["sub"], patient_id=user["sub"], doctor_id=req["doctor_id"],
        )
        con.commit()
        return {
            "request_id": request_id,
            "consent_status": "approved",
            "request_status": next_status,
            "nfc_verified": bool(req["nfc_verified"]),
            "biometric_verified": bool(req["biometric_verified"]),
        }


@router.post("/requests/{request_id}/withdraw")
def withdraw_single_request(request_id: int, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        req = con.execute("SELECT * FROM access_requests WHERE id=? AND patient_id=?", (request_id, user["sub"])).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="Access request not found")
        con.execute(
            "UPDATE access_requests SET consent_status='withdrawn', request_status='withdrawn', decided_at=? WHERE id=?",
            (iso(now()), request_id),
        )
        write_log(
            con, result="consent_withdrawn", reason=f"request_id={request_id}",
            actor_role="patient", actor_id=user["sub"], patient_id=user["sub"], doctor_id=req["doctor_id"],
        )
        con.commit()
        return {"ok": True, "request_id": request_id, "consent_status": "withdrawn"}


@router.get("/cards")
def list_cards(user: dict = Depends(require_patient)):
    with closing(db()) as con:
        return [
            dict(r)
            for r in con.execute(
                "SELECT card_id, active, label, issued_at FROM nfc_cards WHERE patient_id=?", (user["sub"],)
            )
        ]


@router.post("/cards")
def add_card(body: CardAdd, user: dict = Depends(require_patient)):
    cid = body.card_id.strip().upper()
    with closing(db()) as con:
        try:
            con.execute(
                "INSERT INTO nfc_cards(card_id, patient_id, active, label, issued_at) VALUES(?,?,?,?,?)",
                (cid, user["sub"], 1, body.label.strip(), iso(now())),
            )
            write_log(con, result="card_registered", card_id=cid, actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
            con.commit()
        except IntegrityError:
            raise HTTPException(status_code=409, detail="Card ID is already registered")
    return {"ok": True, "card_id": cid}


@router.post("/cards/{card_id}/toggle")
def toggle_card(card_id: str, body: CardToggle, user: dict = Depends(require_patient)):
    cid = card_id.strip().upper()
    with closing(db()) as con:
        row = con.execute("SELECT * FROM nfc_cards WHERE card_id=? AND patient_id=?", (cid, user["sub"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="NFC card not found for this patient")
        con.execute("UPDATE nfc_cards SET active=? WHERE card_id=?", (1 if body.active else 0, cid))
        write_log(
            con, result="card_activated" if body.active else "card_deactivated",
            card_id=cid, actor_role="patient", actor_id=user["sub"], patient_id=user["sub"],
        )
        con.commit()
        return {"ok": True, "card_id": cid, "active": body.active}


@router.get("/logs")
def patient_logs(limit: int = 50, user: dict = Depends(require_patient)):
    safe_limit = max(1, min(limit, 200))
    with closing(db()) as con:
        rows = con.execute(
            "SELECT * FROM access_log WHERE patient_id=? ORDER BY id DESC LIMIT ?",
            (user["sub"], safe_limit),
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/{patient_id}/summary")
def patient_summary(patient_id: int, doctor_id: int, user: dict = Depends(get_current_user)):
    """Backward-compatible summary route now protected by RBAC + consent/emergency check."""
    if user["role"] == "doctor" and user["sub"] != doctor_id:
        raise HTTPException(status_code=403, detail="Doctor identity mismatch")
    if user["role"] == "patient" and user["sub"] != patient_id:
        raise HTTPException(status_code=403, detail="Cannot view another patient's summary")

    with closing(db()) as con:
        t = iso(now())
        if user["role"] == "doctor":
            doc = con.execute("SELECT authorized FROM doctors WHERE id=?", (doctor_id,)).fetchone()
            if not doc or not doc["authorized"]:
                write_log(con, result="unauthorized_doctor", reason="summary blocked", actor_role="doctor", actor_id=doctor_id, patient_id=patient_id, doctor_id=doctor_id)
                con.commit()
                raise HTTPException(status_code=403, detail="Doctor is not authorized")
            granted = con.execute(
                "SELECT * FROM access_requests WHERE patient_id=? AND doctor_id=? "
                "AND request_status='granted' AND consent_status='approved' AND expires_at>=? ORDER BY id DESC LIMIT 1",
                (patient_id, doctor_id, t),
            ).fetchone()
            emer = con.execute(
                "SELECT 1 FROM emergency_grants WHERE patient_id=? AND doctor_id=? AND expires_at>=?",
                (patient_id, doctor_id, t),
            ).fetchone()
            if not (granted or emer):
                write_log(con, result="denied", reason="summary request without active grant", actor_role="doctor", actor_id=doctor_id, patient_id=patient_id, doctor_id=doctor_id)
                con.commit()
                raise HTTPException(status_code=403, detail="No active patient consent or emergency grant")
        p = con.execute("SELECT full_name FROM patients WHERE id=?", (patient_id,)).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Patient not found")
        reports = con.execute(
            "SELECT report_ref, gene, variant, classification, verification_status FROM genomic_reports WHERE patient_id=?",
            (patient_id,),
        ).fetchall()
        write_log(
            con, result="summary_viewed", reason=f"by {user['role']}",
            actor_role=user["role"], actor_id=user["sub"], patient_id=patient_id, doctor_id=doctor_id,
        )
        con.commit()
        return {
            "patient": p["full_name"],
            "fields": [dict(r) for r in reports],
            "note": "Values are as reported in the synthetic document. This is not a diagnosis.",
        }
