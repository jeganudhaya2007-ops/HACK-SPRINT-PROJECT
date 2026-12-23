"""Authentication routes for patients and doctors."""
from contextlib import closing
from sqlite3 import IntegrityError

from fastapi import APIRouter, Depends, HTTPException

from .db import db, iso, now, write_log
from .schemas import LoginRequest, PatientRegister
from .security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/patient/register")
def register_patient(body: PatientRegister):
    email = body.email.strip().lower()
    with closing(db()) as con:
        try:
            cur = con.execute(
                "INSERT INTO patients(full_name, email, password_hash, phone, dob, created_at) VALUES(?,?,?,?,?,?)",
                (body.full_name.strip(), email, hash_password(body.password), body.phone.strip(), body.dob.strip(), iso(now())),
            )
            patient_id = cur.lastrowid
            if body.card_id:
                cid = body.card_id.strip().upper()
                con.execute(
                    "INSERT INTO nfc_cards(card_id, patient_id, active, label, issued_at) VALUES(?,?,?,?,?)",
                    (cid, patient_id, 1, "Registered Card", iso(now())),
                )
            write_log(con, result="patient_registered", reason=email, actor_role="patient", actor_id=patient_id, patient_id=patient_id)
            con.commit()
        except IntegrityError:
            raise HTTPException(status_code=409, detail="Email or NFC card ID is already registered")
    token = create_access_token(patient_id, "patient", email, body.full_name.strip())
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": patient_id, "role": "patient", "name": body.full_name.strip(), "email": email},
    }


@router.post("/patient/login")
def login_patient(body: LoginRequest):
    email = body.email.strip().lower()
    with closing(db()) as con:
        row = con.execute("SELECT * FROM patients WHERE email=?", (email,)).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            write_log(con, result="login_failed", reason=f"patient:{email}", actor_role="patient")
            con.commit()
            raise HTTPException(status_code=401, detail="Invalid email or password")
        write_log(con, result="login_success", reason="patient login", actor_role="patient", actor_id=row["id"], patient_id=row["id"])
        con.commit()
    token = create_access_token(row["id"], "patient", row["email"], row["full_name"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": row["id"], "role": "patient", "name": row["full_name"], "email": row["email"]},
    }


@router.post("/doctor/login")
def login_doctor(body: LoginRequest):
    email = body.email.strip().lower()
    with closing(db()) as con:
        row = con.execute("SELECT * FROM doctors WHERE email=?", (email,)).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            write_log(con, result="login_failed", reason=f"doctor:{email}", actor_role="doctor")
            con.commit()
            raise HTTPException(status_code=401, detail="Invalid email or password")
        write_log(con, result="login_success", reason="doctor login", actor_role="doctor", actor_id=row["id"], doctor_id=row["id"])
        con.commit()
    token = create_access_token(row["id"], "doctor", row["email"], row["full_name"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": row["id"],
            "role": "doctor",
            "name": row["full_name"],
            "email": row["email"],
            "specialization": row["specialization"],
            "authorized": bool(row["authorized"]),
        },
    }


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return {"id": user["sub"], "role": user["role"], "name": user["name"], "email": user["email"]}
