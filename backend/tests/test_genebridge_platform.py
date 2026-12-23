"""Comprehensive tests for GeneBridge Healthcare Intelligence Platform modules."""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["GENOSECURE_DB"] = os.path.join(tempfile.mkdtemp(), "genebridge_platform_test.db")
os.environ["GENOSECURE_DEVICE_KEY"] = "terminal-demo-key"

from fastapi.testclient import TestClient  # noqa: E402
from genosecure.main import app  # noqa: E402

client = TestClient(app)


def _p_tok(email="arun@demo.local", password="PatientDemo@123"):
    r = client.post("/api/auth/patient/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _d_tok(email="priya@demo.local", password="DoctorDemo@123"):
    r = client.post("/api/auth/doctor/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_demo_cases_and_no_qr():
    h = client.get("/api/health").json()
    assert h["qr_workflow"] is False
    assert set(["en", "ta", "hi", "ta-en"]).issubset(set(h["languages"]))
    dc = client.get("/api/gb/demo-cases").json()
    assert dc["synthetic_only"] is True and len(dc["cases"]) == 3


def test_patient_bundle_and_extended_profile():
    tok = _p_tok("arun@demo.local")
    h = {"Authorization": f"Bearer {tok}"}
    b = client.get("/api/gb/patient/bundle", headers=h)
    assert b.status_code == 200
    data = b.json()
    assert data["patient"]["id"] == 1
    assert len(data["observations"]) >= 2
    assert "readiness" in data and data["readiness"]["requires_professional_review"] is True

    u = client.put(
        "/api/gb/patient/profile-ext",
        json={"preferred_language": "ta", "allergies": "None reported", "current_concerns": "Brief staring episodes"},
        headers=h,
    )
    assert u.status_code == 200 and u.json()["ok"] is True


def test_voice_transcript_and_never_invents_confidence():
    tok = _p_tok("arun@demo.local")
    h = {"Authorization": f"Bearer {tok}"}
    r = client.post(
        "/api/gb/voice/transcript",
        json={"original_transcript": "Symptoms eppo start aachu na age 2; speech delay irukku"},
        headers=h,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["detected_language"] == "ta-en"
    assert data["confidence"] is None  # Never invent confidence


def test_document_upload_validation_and_ocr_fallback():
    tok = _p_tok("karthik@demo.local")
    h = {"Authorization": f"Bearer {tok}"}

    # Unsupported extension rejected
    bad = client.post(
        "/api/gb/documents/upload",
        files={"file": ("evil.exe", b"MZ", "application/octet-stream")},
        data={"category": "other"},
        headers=h,
    )
    assert bad.status_code == 400

    # Valid text report upload & protected download
    good = client.post(
        "/api/gb/documents/upload",
        files={"file": ("lab_test.txt", b"HbA1c: 5.9 % (Ref: 4.0 - 5.6 %) Lab: Demo", "text/plain")},
        data={"category": "lab_report", "document_date": "2026-12-01"},
        headers=h,
    )
    assert good.status_code == 200
    doc_id = good.json()["id"]
    assert good.json()["ocr_status"] == "completed"

    # Public download blocked (401), owning patient succeeds (200)
    assert client.get(f"/api/gb/documents/{doc_id}/file").status_code == 401
    assert client.get(f"/api/gb/documents/{doc_id}/file", headers=h).status_code == 200

    # Image OCR gracefully falls back without faking OCR output if Tesseract is absent
    img = client.post(
        "/api/gb/documents/upload",
        files={"file": ("rx_scan.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
        data={"category": "prescription"},
        headers=h,
    )
    assert img.status_code == 200
    assert img.json()["ocr_status"] in ("needs_manual_entry", "needs_review", "failed", "completed")
    assert img.json()["ocr_warning"] or img.json()["ocr_status"] == "completed"

    # Soft delete works
    assert client.delete(f"/api/gb/documents/{doc_id}", headers=h).status_code == 200


def test_ai_extraction_and_verification_lifecycle():
    tok = _p_tok("meena@demo.local")
    h = {"Authorization": f"Bearer {tok}"}

    ext = client.post(
        "/api/gb/extract",
        json={"text": "Father had high cholesterol; LDL blood test done at age 30.", "source_type": "text_intake"},
        headers=h,
    )
    assert ext.status_code == 200
    obs_list = ext.json()["observations"]
    assert len(obs_list) >= 1
    assert all(o["verification_status"] == "needs_verification" for o in obs_list)
    assert all(o["confidence"] is None for o in obs_list)

    oid = obs_list[0]["id"]
    # Edit
    ed = client.post(f"/api/gb/observations/{oid}/verify", json={"action": "edit", "new_value": "Confirmed LDL lab note"}, headers=h)
    assert ed.status_code == 200 and ed.json()["verification_status"] == "edited_by_patient"
    assert len(ed.json()["edit_history"]) == 1
    # Confirm
    cf = client.post(f"/api/gb/observations/{oid}/verify", json={"action": "confirm"}, headers=h)
    assert cf.status_code == 200 and cf.json()["verification_status"] == "confirmed_by_patient"
    # Reject
    rj = client.post(f"/api/gb/observations/{oid}/verify", json={"action": "reject", "note": "incorrect"}, headers=h)
    assert rj.status_code == 200 and rj.json()["verification_status"] == "rejected"


def test_medical_knowledge_search_and_missing_notice():
    found = client.get("/api/gb/knowledge/search", params={"q": "BRCA2"}).json()
    assert found["count"] >= 1
    assert "Educational clinical reference" in found["disclaimer"]

    hpo = client.get("/api/gb/knowledge/search", params={"q": "HP:0001250"}).json()
    assert hpo["count"] >= 1

    missing = client.get("/api/gb/knowledge/search", params={"q": "ZZZ_NONEXISTENT_999"}).json()
    assert missing["count"] == 0
    assert "No reliable matching reference" in missing["message"]


def test_followup_questions_one_at_a_time():
    tok = _p_tok("meena@demo.local")
    h = {"Authorization": f"Bearer {tok}"}

    q1 = client.get("/api/gb/questions/next", params={"lang": "ta"}, headers=h).json()
    assert q1["done"] is False and q1["question"]["code"] == "symptom_onset"
    assert "எப்போது" in q1["question"]["text"]

    ans = client.post(
        "/api/gb/questions/answer",
        json={"question_code": "symptom_onset", "answer_choice": "yes", "answer_text": "Around 2024 (estimated)", "language": "en", "source": "text"},
        headers=h,
    )
    assert ans.status_code == 200

    q2 = client.get("/api/gb/questions/next", params={"lang": "hi"}, headers=h).json()
    assert q2["question"]["code"] != "symptom_onset"  # Never repeatedly asks answered question


def test_timeline_crud():
    tok = _p_tok("meena@demo.local")
    h = {"Authorization": f"Bearer {tok}"}

    c = client.post(
        "/api/gb/timeline",
        json={"event_type": "consultation", "title": "Cardiology review", "event_date": "2026-11-20", "date_precision": "confirmed"},
        headers=h,
    )
    assert c.status_code == 200
    eid = c.json()["id"]
    assert client.put(f"/api/gb/timeline/{eid}", json={"title": "Updated Cardiology review"}, headers=h).status_code == 200
    assert client.delete(f"/api/gb/timeline/{eid}", headers=h).status_code == 200


def test_doctor_review_bundle_rbac_and_pdf_exports():
    p_tok = _p_tok("arun@demo.local")
    d_tok = _d_tok("priya@demo.local")
    unauth_d_tok = _d_tok("unauth@demo.local")

    # Unauthorized doctor blocked
    assert client.get("/api/gb/doctor/patients/1/bundle", headers={"Authorization": f"Bearer {unauth_d_tok}"}).status_code == 403
    assert client.get("/api/gb/pdf/doctor/1", headers={"Authorization": f"Bearer {unauth_d_tok}"}).status_code == 403

    # Authorized doctor with active consent (Arun -> Dr. Priya) succeeds
    dh = {"Authorization": f"Bearer {d_tok}"}
    b = client.get("/api/gb/doctor/patients/1/bundle", headers=dh)
    assert b.status_code == 200
    obs_id = b.json()["observations"][0]["id"]

    # Doctor marks observation reviewed & adds professional note
    rv = client.post(f"/api/gb/doctor/patients/1/observations/{obs_id}/review", json={"review_note": "Reviewed during demo"}, headers=dh)
    assert rv.status_code == 200 and rv.json()["verification_status"] == "reviewed_by_professional"

    nt = client.post(f"/api/gb/doctor/patients/1/notes", json={"section": "symptoms", "note_type": "clinical_note", "content": "Suggest formal neurology consult (demo note)."}, headers=dh)
    assert nt.status_code == 200

    # Patient PDF export works
    ppdf = client.get("/api/gb/pdf/patient", headers={"Authorization": f"Bearer {p_tok}"})
    assert ppdf.status_code == 200 and ppdf.headers["content-type"] == "application/pdf"
    assert ppdf.content.startswith(b"%PDF")

    # Doctor PDF export works
    dpdf = client.get("/api/gb/pdf/doctor/1", headers=dh)
    assert dpdf.status_code == 200 and dpdf.headers["content-type"] == "application/pdf"
    assert dpdf.content.startswith(b"%PDF")

    # End session works
    assert client.post("/api/gb/doctor/patients/1/end-session", headers=dh).status_code == 200
