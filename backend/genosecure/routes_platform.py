"""GeneBridge Healthcare Intelligence Platform API routes.

All patient data access enforces RBAC & explicit consent.
Documents are stored privately on disk (never exposed as public static URLs).
"""
import json
import os
import re
import secrets
from contextlib import closing
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import config
from .db import db, iso, now, write_log
from .location_service import find_nearby_places, geocode_query
from .platform_services import (
    UNCLEAR_WARNING,
    detect_language_simple,
    evaluate_referral_readiness,
    extract_observations_from_text,
    generate_summary_pdf,
    ocr_extract_document,
    parse_prescription_text,
    validate_uploaded_file_bytes,
)
from .security import get_current_user, require_doctor, require_patient

router = APIRouter(prefix="/api/gb", tags=["GeneBridge Platform"])

STORAGE_DIR = os.path.join(config.BACKEND_DIR, "private_storage")
DOC_DIR = os.path.join(STORAGE_DIR, "documents")
AUDIO_DIR = os.path.join(STORAGE_DIR, "audio")
os.makedirs(DOC_DIR, exist_ok=True)
os.makedirs(AUDIO_DIR, exist_ok=True)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_DOC_EXTS = {".pdf", ".jpg", ".jpeg", ".png", ".txt"}
ALLOWED_AUDIO_EXTS = {".webm", ".wav", ".mp3", ".ogg", ".m4a"}


def _verify_doctor_patient_access(con, doctor_id: int, patient_id: int) -> dict:
    """Strictly enforce doctor authorization + active patient consent + NFC/bio verification."""
    doc = con.execute("SELECT authorized FROM doctors WHERE id=?", (doctor_id,)).fetchone()
    if not doc or not doc["authorized"]:
        write_log(con, result="unauthorized_doctor", reason="gb_platform_read_blocked", actor_role="doctor", actor_id=doctor_id, patient_id=patient_id, doctor_id=doctor_id)
        con.commit()
        raise HTTPException(status_code=403, detail="Doctor is not authorized")
    t = iso(now())
    grant = con.execute(
        """
        SELECT * FROM access_requests
        WHERE patient_id=? AND doctor_id=?
          AND request_status='granted' AND consent_status='approved'
          AND nfc_verified=1 AND biometric_verified=1 AND expires_at>=?
        ORDER BY id DESC LIMIT 1
        """,
        (patient_id, doctor_id, t),
    ).fetchone()
    emer = con.execute(
        "SELECT * FROM emergency_grants WHERE patient_id=? AND doctor_id=? AND expires_at>=? ORDER BY id DESC LIMIT 1",
        (patient_id, doctor_id, t),
    ).fetchone()
    if not (grant or emer):
        write_log(con, result="denied", reason="gb_platform_missing_consent", actor_role="doctor", actor_id=doctor_id, patient_id=patient_id, doctor_id=doctor_id)
        con.commit()
        raise HTTPException(status_code=403, detail="Access denied: active patient consent and NFC/biometric verification required")
    return {"basis": "consent_grant" if grant else "emergency_break_glass", "scope": grant["scope"] if grant else "medical,genomic"}


def _fetch_patient_bundle(con, patient_id: int) -> dict:
    patient = con.execute("SELECT id, full_name, email, phone, dob, created_at FROM patients WHERE id=?", (patient_id,)).fetchone()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    ext = con.execute("SELECT * FROM patient_profiles_ext WHERE patient_id=?", (patient_id,)).fetchone()
    family = [dict(r) for r in con.execute("SELECT * FROM family_history WHERE patient_id=? ORDER BY id DESC", (patient_id,))]
    voice = [dict(r) for r in con.execute("SELECT * FROM voice_notes WHERE patient_id=? ORDER BY id DESC", (patient_id,))]
    docs = [dict(r) for r in con.execute("SELECT * FROM documents WHERE patient_id=? AND deleted=0 ORDER BY id DESC", (patient_id,))]
    prescriptions = [dict(r) for r in con.execute("SELECT * FROM prescriptions WHERE patient_id=? ORDER BY id DESC", (patient_id,))]
    investigations = [dict(r) for r in con.execute("SELECT * FROM investigations WHERE patient_id=? ORDER BY id DESC", (patient_id,))]
    genomic = [dict(r) for r in con.execute("SELECT * FROM genomic_reports WHERE patient_id=? ORDER BY id DESC", (patient_id,))]
    observations = []
    for r in con.execute("SELECT * FROM observations WHERE patient_id=? ORDER BY id DESC", (patient_id,)):
        d = dict(r)
        try:
            d["edit_history"] = json.loads(d.get("edit_history_json") or "[]")
        except Exception:
            d["edit_history"] = []
        observations.append(d)
    timeline = [dict(r) for r in con.execute("SELECT * FROM timeline_events WHERE patient_id=? AND deleted=0 ORDER BY event_date ASC, id ASC", (patient_id,))]
    answers = [dict(r) for r in con.execute("SELECT * FROM patient_answers WHERE patient_id=?", (patient_id,))]
    notes = [dict(r) for r in con.execute(
        "SELECT n.*, d.full_name AS doctor_name FROM doctor_notes n JOIN doctors d ON d.id=n.doctor_id WHERE n.patient_id=? ORDER BY n.id DESC",
        (patient_id,),
    )]
    ext_dict = dict(ext) if ext else None
    readiness = evaluate_referral_readiness(ext_dict, observations, family, docs, investigations, answers)
    return {
        "patient": dict(patient),
        "profile_ext": ext_dict,
        "family_history": family,
        "voice_notes": voice,
        "documents": docs,
        "prescriptions": prescriptions,
        "investigations": investigations,
        "genomic_reports": genomic,
        "observations": observations,
        "timeline": timeline,
        "answers": answers,
        "doctor_notes": notes,
        "readiness": readiness,
    }


def _safe_filename(name: str, allowed_exts: set[str]) -> tuple[str, str]:
    base = os.path.basename(name or "file")
    ext = os.path.splitext(base)[1].lower()
    if ext not in allowed_exts:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(allowed_exts))}")
    safe_display = re.sub(r"[^A-Za-z0-9._ -]", "_", base)[:120]
    stored = f"{secrets.token_hex(12)}{ext}"
    return safe_display, stored


# ---- Schemas ----
class ProfileExtUpdate(BaseModel):
    sex_optional: str = ""
    preferred_language: Literal["en", "ta", "hi"] = "en"
    guardian_name: str = ""
    guardian_relation: str = ""
    guardian_phone: str = ""
    allergies: str = ""
    current_concerns: str = ""
    past_history: str = ""
    previous_diagnoses_reported: str = ""
    hospitalizations: str = ""
    procedures: str = ""
    birth_history: str = ""
    developmental_milestones: str = ""
    speech_development: str = ""
    motor_development: str = ""
    learning_behavioral: str = ""


class FamilyHistoryCreate(BaseModel):
    relationship: str = Field(min_length=2, max_length=60)
    condition_name: str = Field(min_length=2, max_length=160)
    reported_age_onset: str = ""
    source_text: str = ""


class VoiceTextSave(BaseModel):
    original_transcript: str = Field(min_length=1, max_length=6000)
    normalized_transcript: str = ""
    detected_language: str = ""
    duration_sec: float = 0
    processing_status: str = "transcribed"
    engine_note: str = "Browser speech / manual transcript"


class ExtractTextRequest(BaseModel):
    text: str = Field(min_length=2, max_length=8000)
    source_type: Literal["text_intake", "voice_note", "document"] = "text_intake"
    source_id: Optional[int] = None
    source_location: str = "Patient intake"


class ObservationUpdate(BaseModel):
    action: Literal["confirm", "edit", "reject"]
    new_value: Optional[str] = None
    note: str = ""


class DocumentUpdate(BaseModel):
    display_name: Optional[str] = None
    category: Optional[str] = None
    ocr_text: Optional[str] = None
    archived: Optional[bool] = None


class PrescriptionCreate(BaseModel):
    document_id: Optional[int] = None
    medicine_name: str = Field(min_length=1, max_length=120)
    strength_as_written: str = ""
    dosage_as_written: str = ""
    frequency_as_written: str = ""
    duration_as_written: str = ""
    prescriber: str = ""
    prescription_date: str = ""
    unclear: bool = False


class InvestigationCreate(BaseModel):
    document_id: Optional[int] = None
    investigation_type: Literal["lab", "imaging", "genetic", "molecular", "specialist"] = "lab"
    test_name: str = Field(min_length=1, max_length=120)
    value_as_written: str = ""
    unit: str = ""
    reference_range: str = ""
    test_date: str = ""
    lab_name: str = ""
    finding_as_written: str = ""


class TimelineCreate(BaseModel):
    event_type: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=2, max_length=160)
    description: str = ""
    event_date: str = Field(min_length=4, max_length=20)
    date_precision: Literal["confirmed", "estimated"] = "estimated"
    source_type: str = "manual"
    source_id: Optional[int] = None


class TimelineUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    event_date: Optional[str] = None
    date_precision: Optional[Literal["confirmed", "estimated"]] = None
    event_type: Optional[str] = None


class AnswerCreate(BaseModel):
    question_code: str
    answer_choice: Literal["yes", "no", "not_sure", "prefer_not_to_answer", "skip"]
    answer_text: str = ""
    language: Literal["en", "ta", "hi", "ta-en"] = "en"
    source: Literal["text", "voice"] = "text"


class DoctorNoteCreate(BaseModel):
    section: str = "general"
    note_type: Literal["clinical_note", "clarification_request", "referral_note"] = "clinical_note"
    content: str = Field(min_length=2, max_length=3000)


class DoctorReviewObservation(BaseModel):
    review_note: str = ""


# ---- Demo Case Info ----
@router.get("/demo-cases")
def demo_cases():
    return {
        "synthetic_only": True,
        "cases": [
            {"patient_id": 1, "email": "arun@demo.local", "card_id": "04A1B2C3", "title": "Case 1 — Early-Onset Neurological Concerns", "description": "Tanglish voice sample, parent-reported staring episodes & speech delay, HPO references."},
            {"patient_id": 2, "email": "meena@demo.local", "card_id": "04D4E5F6", "title": "Case 2 — Scattered Multi-Clinic Records", "description": "Multiple consultations, lipid history, expired prior consent."},
            {"patient_id": 3, "email": "karthik@demo.local", "card_id": "04778899", "title": "Case 3 — Prescription & Lab (Uncertain OCR)", "description": "Includes deliberately illegible medicine name + HbA1c lab report."},
        ],
    }


# ---- Patient Overview & Extended Profile ----
@router.get("/patient/bundle")
def patient_bundle(user: dict = Depends(require_patient)):
    with closing(db()) as con:
        return _fetch_patient_bundle(con, user["sub"])


@router.put("/patient/profile-ext")
def update_profile_ext(body: ProfileExtUpdate, user: dict = Depends(require_patient)):
    ts = iso(now())
    with closing(db()) as con:
        con.execute(
            """
            INSERT INTO patient_profiles_ext(
                patient_id, sex_optional, preferred_language, guardian_name, guardian_relation, guardian_phone,
                allergies, current_concerns, past_history, previous_diagnoses_reported, hospitalizations,
                procedures, birth_history, developmental_milestones, speech_development, motor_development,
                learning_behavioral, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(patient_id) DO UPDATE SET
                sex_optional=excluded.sex_optional, preferred_language=excluded.preferred_language,
                guardian_name=excluded.guardian_name, guardian_relation=excluded.guardian_relation,
                guardian_phone=excluded.guardian_phone, allergies=excluded.allergies,
                current_concerns=excluded.current_concerns, past_history=excluded.past_history,
                previous_diagnoses_reported=excluded.previous_diagnoses_reported,
                hospitalizations=excluded.hospitalizations, procedures=excluded.procedures,
                birth_history=excluded.birth_history, developmental_milestones=excluded.developmental_milestones,
                speech_development=excluded.speech_development, motor_development=excluded.motor_development,
                learning_behavioral=excluded.learning_behavioral, updated_at=excluded.updated_at
            """,
            (
                user["sub"], body.sex_optional, body.preferred_language, body.guardian_name,
                body.guardian_relation, body.guardian_phone, body.allergies, body.current_concerns,
                body.past_history, body.previous_diagnoses_reported, body.hospitalizations,
                body.procedures, body.birth_history, body.developmental_milestones,
                body.speech_development, body.motor_development, body.learning_behavioral, ts,
            ),
        )
        write_log(con, result="profile_updated", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"ok": True, "updated_at": ts}


@router.post("/patient/family-history")
def add_family_history(body: FamilyHistoryCreate, user: dict = Depends(require_patient)):
    ts = iso(now())
    with closing(db()) as con:
        cur = con.execute(
            "INSERT INTO family_history(patient_id, relationship, condition_name, reported_age_onset, source_text, verification_status, created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (user["sub"], body.relationship.strip(), body.condition_name.strip(), body.reported_age_onset.strip(), body.source_text.strip(), "confirmed_by_patient", ts),
        )
        con.commit()
        return {"ok": True, "id": cur.lastrowid}


# ---- Voice Input & Transcripts ----
@router.post("/voice/upload")
async def upload_voice_audio(
    file: UploadFile = File(...),
    duration_sec: float = Form(0),
    transcript: str = Form(""),
    detected_language: str = Form(""),
    consented_storage: int = Form(0),
    user: dict = Depends(require_patient),
):
    display_name, stored = _safe_filename(file.filename or "recording.webm", ALLOWED_AUDIO_EXTS)
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Audio file exceeds 10 MB limit")
    saved_name = ""
    if consented_storage:
        path = os.path.join(AUDIO_DIR, stored)
        with open(path, "wb") as f:
            f.write(content)
        saved_name = stored
    lang = detected_language.strip() or detect_language_simple(transcript)
    status = "transcribed" if transcript.strip() else "audio_received_needs_transcript"
    engine_note = (
        "Browser speech transcript saved (no backend Whisper/ASR key configured; confidence not invented)."
        if transcript.strip()
        else "Audio received. Configure a speech-to-text service for server ASR, or type/edit transcript below."
    )
    ts = iso(now())
    with closing(db()) as con:
        cur = con.execute(
            """
            INSERT INTO voice_notes(
                patient_id, audio_filename, audio_mime, duration_sec, detected_language,
                original_transcript, normalized_transcript, confidence, processing_status,
                engine_note, consented_audio_storage, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                user["sub"], saved_name, file.content_type or "audio/webm", duration_sec, lang,
                transcript.strip(), transcript.strip(), None, status, engine_note,
                1 if consented_storage else 0, ts, ts,
            ),
        )
        vid = cur.lastrowid
        write_log(con, result="voice_saved", reason=f"voice_id={vid}; lang={lang}; bytes={len(content)}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"id": vid, "detected_language": lang, "processing_status": status, "confidence": None, "engine_note": engine_note, "display_name": display_name}


@router.post("/voice/transcript")
def save_voice_transcript(body: VoiceTextSave, user: dict = Depends(require_patient)):
    lang = body.detected_language.strip() or detect_language_simple(body.original_transcript)
    ts = iso(now())
    with closing(db()) as con:
        cur = con.execute(
            """
            INSERT INTO voice_notes(
                patient_id, audio_filename, audio_mime, duration_sec, detected_language,
                original_transcript, normalized_transcript, confidence, processing_status,
                engine_note, consented_audio_storage, created_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                user["sub"], "", "", body.duration_sec, lang,
                body.original_transcript.strip(), (body.normalized_transcript or body.original_transcript).strip(),
                None, body.processing_status, body.engine_note, 0, ts, ts,
            ),
        )
        vid = cur.lastrowid
        write_log(con, result="voice_transcript_saved", reason=f"voice_id={vid}; lang={lang}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"id": vid, "detected_language": lang, "confidence": None, "processing_status": body.processing_status}


# ---- Documents & OCR ----
@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form("other"),
    document_date: str = Form(""),
    user: dict = Depends(require_patient),
):
    display_name, stored = _safe_filename(file.filename or "document.pdf", ALLOWED_DOC_EXTS)
    ext = os.path.splitext(display_name)[1].lower()
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB upload limit")
    ok_bytes, err_msg = validate_uploaded_file_bytes(content, ext)
    if not ok_bytes:
        raise HTTPException(status_code=400, detail=err_msg)

    full_path = os.path.join(DOC_DIR, stored)
    with open(full_path, "wb") as f:
        f.write(content)

    # Infer reliable MIME type from extension when browsers send octet-stream
    mime_map = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".txt": "text/plain"}
    effective_mime = mime_map.get(ext, file.content_type or "application/octet-stream")

    ocr = ocr_extract_document(full_path, effective_mime)
    ts = iso(now())
    parsed_rx: list[dict] = []
    auto_obs_count = 0

    with closing(db()) as con:
        cur = con.execute(
            """
            INSERT INTO documents(
                patient_id, display_name, stored_filename, mime_type, size_bytes, category,
                document_date, ocr_status, ocr_engine, ocr_text, ocr_warning,
                archived, deleted, uploaded_at, updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)
            """,
            (
                user["sub"], display_name, stored, effective_mime,
                len(content), category.strip().lower(), document_date.strip() or ts[:10],
                ocr["ocr_status"], ocr["ocr_engine"], ocr["ocr_text"], ocr["ocr_warning"], 0, ts, ts,
            ),
        )
        doc_id = cur.lastrowid

        # Automatically extract structured items (always 'needs_verification') when text is readable
        if ocr["ocr_text"]:
            for obs in extract_observations_from_text(ocr["ocr_text"], source_location=display_name):
                con.execute(
                    """
                    INSERT INTO observations(
                        patient_id, category, extracted_value, original_statement, source_type,
                        source_id, source_location, confidence, verification_status, edit_history_json,
                        created_at, updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,'[]',?,?)
                    """,
                    (
                        user["sub"], obs["category"], obs["extracted_value"], obs["original_statement"],
                        "document", doc_id, obs["source_location"], None, "needs_verification", ts, ts,
                    ),
                )
                auto_obs_count += 1

            if category.strip().lower() == "prescription":
                for rx in parse_prescription_text(ocr["ocr_text"]):
                    rc = con.execute(
                        "INSERT INTO prescriptions(patient_id,document_id,medicine_name,strength_as_written,dosage_as_written,frequency_as_written,duration_as_written,prescriber,prescription_date,clarity_warning,verification_status,created_at) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            user["sub"], doc_id, rx["medicine_name"], rx["strength_as_written"],
                            rx["dosage_as_written"], rx["frequency_as_written"], rx["duration_as_written"],
                            rx["prescriber"], rx["prescription_date"], rx["clarity_warning"],
                            "needs_verification", ts,
                        ),
                    )
                    parsed_rx.append({**rx, "id": rc.lastrowid})

        con.execute(
            "INSERT INTO timeline_events(patient_id, event_type, title, description, event_date, date_precision, source_type, source_id, verification_status, deleted, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,0,?,?)",
            (user["sub"], "report_upload", f"Uploaded {display_name}", f"Category: {category}; OCR: {ocr['ocr_status']}; Extracted: {auto_obs_count}", document_date.strip() or ts[:10], "confirmed", "document", doc_id, "needs_verification", ts, ts),
        )
        write_log(con, result="document_uploaded", reason=f"doc_id={doc_id}; ocr={ocr['ocr_status']}; rx={len(parsed_rx)}; obs={auto_obs_count}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {
        "id": doc_id,
        "display_name": display_name,
        "mime_type": effective_mime,
        "size_bytes": len(content),
        "category": category,
        "extracted_observations": auto_obs_count,
        "parsed_prescriptions": parsed_rx,
        **ocr,
    }


@router.post("/documents/{doc_id}/retry-ocr")
def retry_document_ocr(doc_id: int, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        doc = con.execute("SELECT * FROM documents WHERE id=? AND patient_id=? AND deleted=0", (doc_id, user["sub"])).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        if not doc["stored_filename"]:
            raise HTTPException(status_code=400, detail="Synthetic demo seed has no physical file to re-process; edit text directly.")
        full_path = os.path.join(DOC_DIR, doc["stored_filename"])
        if not os.path.isfile(full_path):
            raise HTTPException(status_code=404, detail="Stored file not found on server")
        ocr = ocr_extract_document(full_path, doc["mime_type"])
        con.execute(
            "UPDATE documents SET ocr_status=?, ocr_engine=?, ocr_text=?, ocr_warning=?, updated_at=? WHERE id=?",
            (ocr["ocr_status"], ocr["ocr_engine"], ocr["ocr_text"], ocr["ocr_warning"], iso(now()), doc_id),
        )
        write_log(con, result="document_ocr_retried", reason=f"doc_id={doc_id}; status={ocr['ocr_status']}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"id": doc_id, **ocr}


@router.get("/documents/{doc_id}/file")
def download_document(doc_id: int, inline: int = 0, user: dict = Depends(get_current_user)):
    with closing(db()) as con:
        doc = con.execute("SELECT * FROM documents WHERE id=? AND deleted=0", (doc_id,)).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        if user["role"] == "patient" and user["sub"] != doc["patient_id"]:
            raise HTTPException(status_code=403, detail="Forbidden")
        if user["role"] == "doctor":
            _verify_doctor_patient_access(con, user["sub"], doc["patient_id"])
        write_log(con, result="document_viewed" if inline else "document_downloaded", reason=f"doc_id={doc_id}", actor_role=user["role"], actor_id=user["sub"], patient_id=doc["patient_id"])
        con.commit()
        if not doc["stored_filename"]:
            return Response(content=(doc["ocr_text"] or "Synthetic demo record.").encode("utf-8"), media_type="text/plain")
        full_path = os.path.join(DOC_DIR, doc["stored_filename"])
        if not os.path.isfile(full_path):
            raise HTTPException(status_code=404, detail="Stored file not found")
        disp = "inline" if inline else "attachment"
        return FileResponse(full_path, media_type=doc["mime_type"], headers={"Content-Disposition": f'{disp}; filename="{doc["display_name"]}"'})


@router.put("/documents/{doc_id}")
def update_document(doc_id: int, body: DocumentUpdate, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        doc = con.execute("SELECT * FROM documents WHERE id=? AND patient_id=? AND deleted=0", (doc_id, user["sub"])).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        ts = iso(now())
        con.execute(
            "UPDATE documents SET display_name=?, category=?, ocr_text=?, archived=?, updated_at=? WHERE id=?",
            (
                body.display_name.strip() if body.display_name else doc["display_name"],
                body.category.strip() if body.category else doc["category"],
                body.ocr_text if body.ocr_text is not None else doc["ocr_text"],
                (1 if body.archived else 0) if body.archived is not None else doc["archived"],
                ts, doc_id,
            ),
        )
        con.commit()
    return {"ok": True}


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: int, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        doc = con.execute("SELECT * FROM documents WHERE id=? AND patient_id=?", (doc_id, user["sub"])).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        con.execute("UPDATE documents SET deleted=1, updated_at=? WHERE id=?", (iso(now()), doc_id))
        write_log(con, result="document_deleted", reason=f"doc_id={doc_id} (soft delete)", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"ok": True}


@router.post("/prescriptions")
def add_prescription(body: PrescriptionCreate, user: dict = Depends(require_patient)):
    ts = iso(now())
    warn = UNCLEAR_WARNING if body.unclear else ""
    with closing(db()) as con:
        cur = con.execute(
            "INSERT INTO prescriptions(patient_id,document_id,medicine_name,strength_as_written,dosage_as_written,frequency_as_written,duration_as_written,prescriber,prescription_date,clarity_warning,verification_status,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (user["sub"], body.document_id, body.medicine_name.strip(), body.strength_as_written, body.dosage_as_written, body.frequency_as_written, body.duration_as_written, body.prescriber, body.prescription_date, warn, "needs_verification", ts),
        )
        con.commit()
        return {"ok": True, "id": cur.lastrowid, "clarity_warning": warn}


@router.post("/investigations")
def add_investigation(body: InvestigationCreate, user: dict = Depends(require_patient)):
    ts = iso(now())
    with closing(db()) as con:
        cur = con.execute(
            "INSERT INTO investigations(patient_id,document_id,investigation_type,test_name,value_as_written,unit,reference_range,test_date,lab_name,finding_as_written,clarity_warning,verification_status,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (user["sub"], body.document_id, body.investigation_type, body.test_name.strip(), body.value_as_written, body.unit, body.reference_range, body.test_date, body.lab_name, body.finding_as_written, "", "needs_verification", ts),
        )
        con.commit()
        return {"ok": True, "id": cur.lastrowid}


# ---- AI-Assisted Extraction & Verification (Evidence Chain) ----
@router.post("/extract")
def extract_observations(body: ExtractTextRequest, user: dict = Depends(require_patient)):
    items = extract_observations_from_text(body.text, source_location=body.source_location)
    ts = iso(now())
    created = []
    with closing(db()) as con:
        for item in items:
            cur = con.execute(
                """
                INSERT INTO observations(
                    patient_id, category, extracted_value, original_statement, source_type,
                    source_id, source_location, confidence, verification_status, edit_history_json,
                    created_at, updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,'[]',?,?)
                """,
                (
                    user["sub"], item["category"], item["extracted_value"], item["original_statement"],
                    body.source_type, body.source_id, item["source_location"],
                    None, "needs_verification", ts, ts,
                ),
            )
            created.append({**item, "id": cur.lastrowid})
        write_log(con, result="observations_extracted", reason=f"count={len(created)}; source={body.source_type}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"extracted_count": len(created), "note": "Extracted items start as 'needs_verification'. Never auto-confirmed.", "observations": created}


@router.post("/observations/{obs_id}/verify")
def verify_observation(obs_id: int, body: ObservationUpdate, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        row = con.execute("SELECT * FROM observations WHERE id=? AND patient_id=?", (obs_id, user["sub"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Observation not found")
        ts = iso(now())
        history = json.loads(row["edit_history_json"] or "[]")
        new_val = row["extracted_value"]
        if body.action == "confirm":
            status = "confirmed_by_patient"
        elif body.action == "edit":
            if not body.new_value or not body.new_value.strip():
                raise HTTPException(status_code=422, detail="new_value required for edit")
            new_val = body.new_value.strip()
            status = "edited_by_patient"
        else:
            status = "rejected"
        history.append({"ts": ts, "actor": "patient", "action": body.action, "old_value": row["extracted_value"], "new_value": new_val, "note": body.note})
        con.execute(
            "UPDATE observations SET extracted_value=?, verification_status=?, edit_history_json=?, updated_at=? WHERE id=?",
            (new_val, status, json.dumps(history), ts, obs_id),
        )
        write_log(con, result=f"observation_{body.action}", reason=f"obs_id={obs_id}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
        return {"ok": True, "id": obs_id, "verification_status": status, "extracted_value": new_val, "edit_history": history}


# ---- Follow-Up Questions (One at a Time) ----
@router.get("/questions/next")
def next_followup_question(lang: Literal["en", "ta", "hi"] = "en", user: dict = Depends(require_patient)):
    with closing(db()) as con:
        answered = {r["question_code"] for r in con.execute("SELECT question_code FROM patient_answers WHERE patient_id=?", (user["sub"],))}
        all_q = [dict(r) for r in con.execute("SELECT * FROM question_definitions ORDER BY sort_order ASC")]
        remaining = [q for q in all_q if q["code"] not in answered]
        if not remaining:
            return {"done": True, "total": len(all_q), "answered": len(answered), "question": None}
        q = remaining[0]
        return {
            "done": False,
            "total": len(all_q),
            "answered": len(answered),
            "question": {
                "code": q["code"],
                "category": q["category"],
                "text": q[f"text_{lang}"],
                "explanation": q[f"explain_{lang}"],
                "text_en": q["text_en"],
                "text_ta": q["text_ta"],
                "text_hi": q["text_hi"],
            },
        }


@router.post("/questions/answer")
def answer_question(body: AnswerCreate, user: dict = Depends(require_patient)):
    ts = iso(now())
    with closing(db()) as con:
        q = con.execute("SELECT * FROM question_definitions WHERE code=?", (body.question_code,)).fetchone()
        if not q:
            raise HTTPException(status_code=404, detail="Question code not found")
        con.execute(
            """
            INSERT INTO patient_answers(patient_id, question_code, answer_choice, answer_text, language, source, created_at)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(patient_id, question_code) DO UPDATE SET
                answer_choice=excluded.answer_choice, answer_text=excluded.answer_text,
                language=excluded.language, source=excluded.source, created_at=excluded.created_at
            """,
            (user["sub"], body.question_code, body.answer_choice, body.answer_text.strip(), body.language, body.source, ts),
        )
        if body.answer_text.strip() and body.answer_choice not in ("skip", "prefer_not_to_answer"):
            con.execute(
                "INSERT INTO observations(patient_id, category, extracted_value, original_statement, source_type, source_id, source_location, confidence, verification_status, edit_history_json, created_at, updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,'[]',?,?)",
                (user["sub"], q["category"], f"Follow-up ({body.answer_choice}): {body.answer_text.strip()}", body.answer_text.strip(), "followup_question", None, body.question_code, None, "confirmed_by_patient", ts, ts),
            )
        write_log(con, result="followup_answered", reason=f"{body.question_code}={body.answer_choice}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"ok": True, "question_code": body.question_code, "answer_choice": body.answer_choice}


# ---- Interactive Timeline CRUD ----
@router.post("/timeline")
def create_timeline_event(body: TimelineCreate, user: dict = Depends(require_patient)):
    ts = iso(now())
    with closing(db()) as con:
        cur = con.execute(
            "INSERT INTO timeline_events(patient_id, event_type, title, description, event_date, date_precision, source_type, source_id, verification_status, deleted, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,0,?,?)",
            (user["sub"], body.event_type, body.title.strip(), body.description.strip(), body.event_date, body.date_precision, body.source_type, body.source_id, "confirmed_by_patient", ts, ts),
        )
        con.commit()
        return {"ok": True, "id": cur.lastrowid}


@router.put("/timeline/{event_id}")
def update_timeline_event(event_id: int, body: TimelineUpdate, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        ev = con.execute("SELECT * FROM timeline_events WHERE id=? AND patient_id=? AND deleted=0", (event_id, user["sub"])).fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="Timeline event not found")
        con.execute(
            "UPDATE timeline_events SET event_type=?, title=?, description=?, event_date=?, date_precision=?, updated_at=? WHERE id=?",
            (
                body.event_type or ev["event_type"],
                body.title.strip() if body.title else ev["title"],
                body.description if body.description is not None else ev["description"],
                body.event_date or ev["event_date"],
                body.date_precision or ev["date_precision"],
                iso(now()), event_id,
            ),
        )
        con.commit()
    return {"ok": True}


@router.delete("/timeline/{event_id}")
def delete_timeline_event(event_id: int, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        ev = con.execute("SELECT * FROM timeline_events WHERE id=? AND patient_id=?", (event_id, user["sub"])).fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="Timeline event not found")
        con.execute("UPDATE timeline_events SET deleted=1, updated_at=? WHERE id=?", (iso(now()), event_id))
        con.commit()
    return {"ok": True}


# ---- Medical Knowledge Base (Educational Reference Only) ----
@router.get("/knowledge/search")
def search_knowledge(q: str = "", entry_type: str = ""):
    term = f"%{q.strip()}%"
    with closing(db()) as con:
        if entry_type.strip():
            rows = con.execute(
                "SELECT * FROM medical_references WHERE entry_type=? AND "
                "(name LIKE ? OR alt_names LIKE ? OR phenotypes LIKE ? OR hpo_ids LIKE ? OR gene_associations LIKE ? OR stable_id LIKE ?)",
                (entry_type.strip(), term, term, term, term, term, term),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM medical_references WHERE "
                "name LIKE ? OR alt_names LIKE ? OR phenotypes LIKE ? OR hpo_ids LIKE ? OR gene_associations LIKE ? OR stable_id LIKE ?",
                (term, term, term, term, term, term),
            ).fetchall()
        if not rows:
            return {
                "count": 0,
                "message": "No reliable matching reference was found in the available knowledge base.",
                "disclaimer": "Educational clinical reference — requires independent professional assessment.",
                "results": [],
            }
        return {
            "count": len(rows),
            "disclaimer": "Educational clinical reference — requires independent professional assessment. Not a diagnostic authority.",
            "results": [dict(r) for r in rows],
        }


# ---- Doctor Review Suite (Strictly Consent-Enforced) ----
@router.get("/doctor/patients/{patient_id}/bundle")
def doctor_patient_bundle(patient_id: int, user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        access = _verify_doctor_patient_access(con, user["sub"], patient_id)
        bundle = _fetch_patient_bundle(con, patient_id)
        scopes = set(access["scope"].split(","))
        if "genomic" not in scopes:
            bundle["genomic_reports"] = []
        if "medical" not in scopes:
            bundle["prescriptions"] = []
            bundle["investigations"] = []
        refs = [dict(r) for r in con.execute("SELECT * FROM medical_references")]
        con.execute("INSERT INTO access_sessions(patient_id, doctor_id, started_at, status) VALUES(?,?,?,'active')", (patient_id, user["sub"], iso(now())))
        write_log(con, result="doctor_bundle_viewed", reason=f"basis={access['basis']}; scope={access['scope']}", actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"])
        con.commit()
        return {**bundle, "access_meta": access, "medical_references": refs}


@router.post("/doctor/patients/{patient_id}/observations/{obs_id}/review")
def doctor_review_observation(patient_id: int, obs_id: int, body: DoctorReviewObservation, user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        _verify_doctor_patient_access(con, user["sub"], patient_id)
        row = con.execute("SELECT * FROM observations WHERE id=? AND patient_id=?", (obs_id, patient_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Observation not found")
        ts = iso(now())
        history = json.loads(row["edit_history_json"] or "[]")
        history.append({"ts": ts, "actor": f"doctor:{user['sub']}", "action": "reviewed", "note": body.review_note})
        con.execute(
            "UPDATE observations SET verification_status='reviewed_by_professional', reviewed_by_doctor_id=?, review_note=?, edit_history_json=?, updated_at=? WHERE id=?",
            (user["sub"], body.review_note, json.dumps(history), ts, obs_id),
        )
        write_log(con, result="observation_reviewed", reason=f"obs_id={obs_id}", actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"])
        con.commit()
    return {"ok": True, "obs_id": obs_id, "verification_status": "reviewed_by_professional"}


@router.post("/doctor/patients/{patient_id}/notes")
def doctor_add_note(patient_id: int, body: DoctorNoteCreate, user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        _verify_doctor_patient_access(con, user["sub"], patient_id)
        ts = iso(now())
        cur = con.execute(
            "INSERT INTO doctor_notes(patient_id, doctor_id, section, note_type, content, created_at) VALUES(?,?,?,?,?,?)",
            (patient_id, user["sub"], body.section, body.note_type, body.content.strip(), ts),
        )
        write_log(con, result="doctor_note_added", reason=f"type={body.note_type}; section={body.section}", actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"])
        con.commit()
        return {"ok": True, "id": cur.lastrowid, "created_at": ts}


@router.post("/doctor/patients/{patient_id}/end-session")
def doctor_end_session(patient_id: int, user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        ts = iso(now())
        con.execute(
            "UPDATE access_sessions SET ended_at=?, status='ended' WHERE patient_id=? AND doctor_id=? AND status='active'",
            (ts, patient_id, user["sub"]),
        )
        write_log(con, result="doctor_session_ended", actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"])
        con.commit()
    return {"ok": True, "ended_at": ts}


# ---- PDF Exports ----
@router.get("/pdf/patient")
def export_patient_pdf(user: dict = Depends(require_patient)):
    with closing(db()) as con:
        b = _fetch_patient_bundle(con, user["sub"])
        refs = [dict(r) for r in con.execute("SELECT * FROM medical_references")]
        write_log(con, result="pdf_exported", reason="patient_summary", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    pdf_bytes = generate_summary_pdf(mode="patient", references=refs, **b)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="genebridge_patient_{user["sub"]}_summary.pdf"'})


@router.get("/pdf/doctor/{patient_id}")
def export_doctor_pdf(patient_id: int, user: dict = Depends(require_doctor)):
    with closing(db()) as con:
        _verify_doctor_patient_access(con, user["sub"], patient_id)
        b = _fetch_patient_bundle(con, patient_id)
        refs = [dict(r) for r in con.execute("SELECT * FROM medical_references")]
        write_log(con, result="pdf_exported", reason="doctor_summary", actor_role="doctor", actor_id=user["sub"], patient_id=patient_id, doctor_id=user["sub"])
        con.commit()
    pdf_bytes = generate_summary_pdf(mode="doctor", references=refs, **b)
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="genebridge_doctor_patient_{patient_id}_summary.pdf"'})


# ---- Smart Prescription Review & Parsing ----
class PrescriptionUpdate(BaseModel):
    medicine_name: Optional[str] = None
    strength_as_written: Optional[str] = None
    dosage_as_written: Optional[str] = None
    frequency_as_written: Optional[str] = None
    duration_as_written: Optional[str] = None
    prescriber: Optional[str] = None
    prescription_date: Optional[str] = None
    action: Literal["confirm", "edit", "reject"] = "edit"


class PrescriptionParseRequest(BaseModel):
    text: str = Field(min_length=2, max_length=12000)
    document_id: Optional[int] = None


@router.post("/prescriptions/parse")
def parse_and_save_prescription(body: PrescriptionParseRequest, user: dict = Depends(require_patient)):
    items = parse_prescription_text(body.text)
    ts = iso(now())
    saved = []
    with closing(db()) as con:
        for rx in items:
            cur = con.execute(
                "INSERT INTO prescriptions(patient_id,document_id,medicine_name,strength_as_written,dosage_as_written,frequency_as_written,duration_as_written,prescriber,prescription_date,clarity_warning,verification_status,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    user["sub"], body.document_id, rx["medicine_name"], rx["strength_as_written"],
                    rx["dosage_as_written"], rx["frequency_as_written"], rx["duration_as_written"],
                    rx["prescriber"], rx["prescription_date"], rx["clarity_warning"], "needs_verification", ts,
                ),
            )
            saved.append({**rx, "id": cur.lastrowid})
        write_log(con, result="prescription_parsed", reason=f"count={len(saved)}; doc_id={body.document_id}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {
        "count": len(saved),
        "note": "Extracted as written. Never modify, stop, or start medication without confirming with your prescribing doctor or pharmacist.",
        "prescriptions": saved,
    }


@router.put("/prescriptions/{rx_id}")
def update_or_verify_prescription(rx_id: int, body: PrescriptionUpdate, user: dict = Depends(require_patient)):
    with closing(db()) as con:
        row = con.execute("SELECT * FROM prescriptions WHERE id=? AND patient_id=?", (rx_id, user["sub"])).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Prescription entry not found")
        if body.action == "confirm":
            new_status = "confirmed_by_patient"
        elif body.action == "reject":
            new_status = "rejected"
        else:
            new_status = "edited_by_patient"
        con.execute(
            """
            UPDATE prescriptions
            SET medicine_name=?, strength_as_written=?, dosage_as_written=?, frequency_as_written=?,
                duration_as_written=?, prescriber=?, prescription_date=?, verification_status=?
            WHERE id=?
            """,
            (
                (body.medicine_name if body.medicine_name is not None else row["medicine_name"]).strip() or row["medicine_name"],
                body.strength_as_written if body.strength_as_written is not None else row["strength_as_written"],
                body.dosage_as_written if body.dosage_as_written is not None else row["dosage_as_written"],
                body.frequency_as_written if body.frequency_as_written is not None else row["frequency_as_written"],
                body.duration_as_written if body.duration_as_written is not None else row["duration_as_written"],
                body.prescriber if body.prescriber is not None else row["prescriber"],
                body.prescription_date if body.prescription_date is not None else row["prescription_date"],
                new_status,
                rx_id,
            ),
        )
        write_log(con, result=f"prescription_{body.action}", reason=f"rx_id={rx_id}", actor_role="patient", actor_id=user["sub"], patient_id=user["sub"])
        con.commit()
    return {"ok": True, "id": rx_id, "verification_status": new_status}


# ---- Location-Based Nearby Doctors / Hospitals & Pharmacies (Backend-Only API Keys) ----
@router.get("/nearby/geocode")
def nearby_geocode(q: str):
    if not (q or "").strip() or len(q.strip()) < 2:
        raise HTTPException(status_code=400, detail="Enter a city, area, or PIN code (min 2 chars).")
    return geocode_query(q)


@router.get("/nearby/doctors")
def nearby_doctors(
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    q: str = "",
    radius_m: int = 5000,
    specialty: str = "",
    search: str = "",
    user: dict = Depends(get_current_user),
):
    return find_nearby_places(
        kind="doctor",
        lat=lat,
        lon=lon,
        query=q,
        radius_m=radius_m,
        specialty=specialty,
        search_q=search,
    )


@router.get("/nearby/pharmacies")
def nearby_pharmacies(
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    q: str = "",
    radius_m: int = 5000,
    search: str = "",
    user: dict = Depends(get_current_user),
):
    return find_nearby_places(
        kind="pharmacy",
        lat=lat,
        lon=lon,
        query=q,
        radius_m=radius_m,
        search_q=search,
    )
