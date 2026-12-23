"""Doctor routes: profile, patient search, access requests, least-privilege record access, audit history."""
from contextlib import closing
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException

from .db import db, iso, now, write_log
from .schemas import AccessRequestCreate
from .security import require_doctor

router = APIRouter(prefix="/api/doctor", tags=["Doctor"])


@router.get("/profile")
def get_profile(user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        row = con.execute(
            "SELECT id, full_name, email, specialization, hospital, license_no, authorized, created_at FROM doctors WHERE id=?",
            (user["sub"],),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Doctor not found")
        return {**dict(row), "authorized": bool(row["authorized"])}


@router.get("/patients/search")
def search_patients(q: str = "", user: dict = Depends(require_doctor)):
    """Returns basic non-sensitive directory info only — never medical/genomic records."""
    term = f"%{q.strip()}%"
    with closing(db()) as con:
        rows = con.execute(
            "SELECT id, full_name, email FROM patients WHERE full_name LIKE ? OR email LIKE ? ORDER BY id ASC LIMIT 25",
            (term, term),
        ).fetchall()
        return [dict(r) for r in rows]


@router.post("/requests")
def create_access_request(body: AccessRequestCreate, user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        doc = con.execute("SELECT * FROM doctors WHERE id=?", (user["sub"],)).fetchone()
        if not doc or not doc["authorized"]:
            write_log(
                con, result="unauthorized_doctor", reason="Blocked access request creation",
                actor_role="doctor", actor_id=user["sub"], patient_id=body.patient_id, doctor_id=user["sub"],
            )
            con.commit()
            raise HTTPException(status_code=403, detail="Unauthorized doctor cannot request patient records")

        patient = con.execute("SELECT id, full_name FROM patients WHERE id=?", (body.patient_id,)).fetchone()
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")

        allowed_scopes = {"medical", "genomic"}
        requested_scopes = [s.strip().lower() for s in body.scope.split(",") if s.strip().lower() in allowed_scopes]
        if not requested_scopes:
            raise HTTPException(status_code=422, detail="Scope must include 'medical' and/or 'genomic'")
        scope_clean = ",".join(sorted(set(requested_scopes)))

        t = now()
        exp = iso(t + timedelta(minutes=body.duration_minutes))
        cur = con.execute(
            """
            INSERT INTO access_requests(
                patient_id, doctor_id, scope, purpose,
                nfc_verified, biometric_verified, biometric_mode,
                consent_status, request_status, created_at, expires_at
            ) VALUES(?,?,?,?,0,0,'simulated','pending','pending',?,?)
            """,
            (body.patient_id, user["sub"], scope_clean, body.purpose.strip(), iso(t), exp),
        )
        req_id = cur.lastrowid
        write_log(
            con, result="access_requested", reason=f"request_id={req_id}; scope={scope_clean}; purpose={body.purpose.strip()}",
            actor_role="doctor", actor_id=user["sub"], patient_id=body.patient_id, doctor_id=user["sub"],
        )
        con.commit()
        return {
            "request_id": req_id,
            "patient_id": body.patient_id,
            "patient_name": patient["full_name"],
            "scope": scope_clean,
            "purpose": body.purpose.strip(),
            "consent_status": "pending",
            "request_status": "pending",
            "expires_at": exp,
        }


@router.get("/requests")
def list_doctor_requests(user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        t = iso(now())
        con.execute(
            "UPDATE access_requests SET consent_status='expired', request_status='expired' "
            "WHERE doctor_id=? AND expires_at < ? AND request_status IN ('pending','granted')",
            (user["sub"], t),
        )
        con.commit()
        rows = con.execute(
            """
            SELECT r.*, p.full_name AS patient_name
            FROM access_requests r
            JOIN patients p ON p.id = r.patient_id
            WHERE r.doctor_id=?
            ORDER BY r.id DESC
            """,
            (user["sub"],),
        ).fetchall()
        return [dict(r) for r in rows]


@router.get("/patients/{patient_id}/records")
def get_authorized_records(patient_id: int, user: dict = Depends(require_doctor)):
    """Enforces ALL authorization checks and least-privilege scope filtering."""
    with closing(db()) as con:
        doc = con.execute("SELECT * FROM doctors WHERE id=?", (user["sub"],)).fetchone()
        if not doc or not doc["authorized"]:
            write_log(
                con, result="unauthorized_doctor", reason="Record read blocked",
                actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"],
            )
            con.commit()
            raise HTTPException(status_code=403, detail="Doctor is not authorized")

        t = iso(now())
        grant = con.execute(
            """
            SELECT * FROM access_requests
            WHERE patient_id=? AND doctor_id=?
              AND request_status='granted'
              AND consent_status='approved'
              AND nfc_verified=1
              AND biometric_verified=1
              AND expires_at>=?
            ORDER BY id DESC LIMIT 1
            """,
            (patient_id, user["sub"], t),
        ).fetchone()
        emer = con.execute(
            "SELECT * FROM emergency_grants WHERE patient_id=? AND doctor_id=? AND expires_at>=? ORDER BY id DESC LIMIT 1",
            (patient_id, user["sub"], t),
        ).fetchone()

        if not (grant or emer):
            write_log(
                con, result="denied", reason="Missing verified NFC/biometric/consent grant",
                actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"],
            )
            con.commit()
            raise HTTPException(
                status_code=403,
                detail="Access denied: requires NFC verification, biometric verification, and active patient consent",
            )

        patient = con.execute("SELECT id, full_name FROM patients WHERE id=?", (patient_id,)).fetchone()
        if not patient:
            raise HTTPException(status_code=404, detail="Patient not found")

        scopes = set(grant["scope"].split(",")) if grant else {"medical", "genomic"}
        medical = []
        genomic = []
        if "medical" in scopes:
            medical = [
                dict(r)
                for r in con.execute(
                    "SELECT id, title, category, summary, recorded_date, review_status FROM medical_records WHERE patient_id=?",
                    (patient_id,),
                )
            ]
        if "genomic" in scopes:
            genomic = [
                dict(r)
                for r in con.execute(
                    "SELECT id, report_ref, gene, variant, classification, verification_status, summary_note "
                    "FROM genomic_reports WHERE patient_id=?",
                    (patient_id,),
                )
            ]
        mode_note = "consent_grant" if grant else "emergency_break_glass"
        write_log(
            con, result="records_viewed", reason=f"{mode_note}; scopes={','.join(sorted(scopes))}",
            actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"],
        )
        con.commit()
        return {
            "patient": dict(patient),
            "access_basis": mode_note,
            "scopes_granted": sorted(scopes),
            "expires_at": grant["expires_at"] if grant else emer["expires_at"],
            "biometric_mode": grant["biometric_mode"] if grant else "emergency_override",
            "medical_records": medical,
            "genomic_reports": genomic,
            "disclaimer": "Synthetic prototype data only. Values are as reported and do not constitute a diagnosis.",
        }


@router.get("/logs")
def doctor_logs(limit: int = 50, user: dict = Depends(require_doctor)):
    safe_limit = max(1, min(limit, 200))
    with closing(db()) as con:
        rows = con.execute(
            "SELECT * FROM access_log WHERE doctor_id=? ORDER BY id DESC LIMIT ?",
            (user["sub"], safe_limit),
        ).fetchall()
        return [dict(r) for r in rows]
