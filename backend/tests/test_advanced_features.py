"""Tests for advanced GeneBridge features: PDF/image validation, auto prescription parsing, OCR retry, cross-patient access denial, and nearby doctor/pharmacy endpoints."""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["GENOSECURE_DB"] = os.path.join(tempfile.mkdtemp(), "genebridge_adv_test.db")
os.environ["GENOSECURE_DEVICE_KEY"] = "terminal-demo-key"

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402
from genosecure.main import app  # noqa: E402

client = TestClient(app)


def _login(email, password="PatientDemo@123"):
    r = client.post("/api/auth/patient/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _make_pdf_bytes(lines):
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 750
    for ln in lines:
        c.drawString(50, y, ln)
        y -= 20
    c.save()
    return buf.getvalue()


def _make_png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (80, 40), color=(240, 248, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_real_pdf_prescription_upload_auto_extracts_and_parses():
    tok = _login("arun@demo.local")
    h = {"Authorization": f"Bearer {tok}"}

    pdf = _make_pdf_bytes([
        "Dr. Demo Clinician  2026-12-20",
        "Rx: Tab. ExampleMed 10mg OD x 30 days",
        "Rx: [UNCLEAR] Ato??? 5mg",
    ])
    up = client.post(
        "/api/gb/documents/upload",
        files={"file": ("rx_sample.pdf", pdf, "application/pdf")},
        data={"category": "prescription", "document_date": "2026-12-20"},
        headers=h,
    )
    assert up.status_code == 200, up.text
    data = up.json()
    assert data["ocr_status"] == "completed"
    assert data["ocr_engine"] == "pypdf_text_layer"
    assert "ExampleMed" in data["ocr_text"]
    assert data["extracted_observations"] >= 1
    assert len(data["parsed_prescriptions"]) >= 1

    rx1 = data["parsed_prescriptions"][0]
    assert rx1["strength_as_written"] == "10mg"
    assert rx1["frequency_as_written"].upper() == "OD"
    assert "30 days" in rx1["duration_as_written"]
    assert rx1["verification_status"] == "needs_verification"

    # Confirm uncertain item warning is flagged on second line
    assert any(rx["clarity_warning"] for rx in data["parsed_prescriptions"])

    # Patient confirms/edits prescription
    edit = client.put(
        f"/api/gb/prescriptions/{rx1['id']}",
        json={"action": "confirm"},
        headers=h,
    )
    assert edit.status_code == 200 and edit.json()["verification_status"] == "confirmed_by_patient"

    # Inline preview succeeds for owning patient
    prev = client.get(f"/api/gb/documents/{data['id']}/file", params={"inline": 1}, headers=h)
    assert prev.status_code == 200 and prev.content.startswith(b"%PDF")

    # Cross-patient access strictly blocked (Meena cannot view Arun's document)
    tok_meena = _login("meena@demo.local")
    assert client.get(f"/api/gb/documents/{data['id']}/file", headers={"Authorization": f"Bearer {tok_meena}"}).status_code == 403

    # Retry OCR works cleanly
    retry = client.post(f"/api/gb/documents/{data['id']}/retry-ocr", headers=h)
    assert retry.status_code == 200 and retry.json()["ocr_status"] == "completed"


def test_corrupted_empty_and_spoofed_files_rejected():
    tok = _login("karthik@demo.local")
    h = {"Authorization": f"Bearer {tok}"}

    # Empty file rejected
    empty = client.post("/api/gb/documents/upload", files={"file": ("empty.pdf", b"", "application/pdf")}, headers=h)
    assert empty.status_code == 400 and "empty" in empty.json()["detail"].lower()

    # Spoofed PDF rejected
    fake_pdf = client.post("/api/gb/documents/upload", files={"file": ("fake.pdf", b"not a real pdf", "application/pdf")}, headers=h)
    assert fake_pdf.status_code == 400 and "pdf" in fake_pdf.json()["detail"].lower()

    # Spoofed PNG rejected
    fake_png = client.post("/api/gb/documents/upload", files={"file": ("fake.png", b"hello world", "image/png")}, headers=h)
    assert fake_png.status_code == 400 and "png" in fake_png.json()["detail"].lower()

    # Unsupported extension rejected
    exe = client.post("/api/gb/documents/upload", files={"file": ("bad.exe", b"MZ1234", "application/octet-stream")}, headers=h)
    assert exe.status_code == 400

    # Valid PNG saved cleanly with honest Tesseract-absent fallback notice
    valid_png = client.post("/api/gb/documents/upload", files={"file": ("scan.png", _make_png_bytes(), "image/png")}, headers=h)
    assert valid_png.status_code == 200
    assert valid_png.json()["ocr_status"] in ("needs_manual_entry", "needs_review", "completed")


def test_prescription_parse_endpoint_never_invents_missing_fields():
    tok = _login("meena@demo.local")
    h = {"Authorization": f"Bearer {tok}"}
    r = client.post(
        "/api/gb/prescriptions/parse",
        json={"text": "Rx: Tab. UnspecifiedMed\nNote: see doctor"},
        headers=h,
    )
    assert r.status_code == 200
    rx = r.json()["prescriptions"][0]
    assert rx["strength_as_written"] == ""
    assert rx["frequency_as_written"] == ""
    assert rx["duration_as_written"] == ""
    assert "Incomplete details" in rx["clarity_warning"]


def test_nearby_endpoints_require_auth_and_never_fabricate():
    # Unauthenticated blocked
    assert client.get("/api/gb/nearby/doctors", params={"q": "Chennai"}).status_code == 401
    assert client.get("/api/gb/nearby/pharmacies", params={"q": "Chennai"}).status_code == 401

    tok = _login("arun@demo.local")
    h = {"Authorization": f"Bearer {tok}"}

    # Missing location returns clear prompt
    missing = client.get("/api/gb/nearby/doctors", headers=h)
    assert missing.status_code == 200 and missing.json()["available"] is False
    assert missing.json()["results"] == []

    # Geocode validation error on too-short query
    assert client.get("/api/gb/nearby/geocode", params={"q": "x"}).status_code == 400

    # Verify live/offline handling returns either real results or honest unavailable notice (never fake)
    res_doc = client.get("/api/gb/nearby/doctors", params={"lat": 13.0827, "lon": 80.2707, "radius_m": 2000}, headers=h)
    assert res_doc.status_code == 200
    d = res_doc.json()
    assert "results" in d and "source" in d
    if not d["available"]:
        assert d["results"] == [] and "No fabricated" in d["message"]

    res_ph = client.get("/api/gb/nearby/pharmacies", params={"lat": 13.0827, "lon": 80.2707, "radius_m": 2000}, headers=h)
    assert res_ph.status_code == 200
    p = res_ph.json()
    assert "results" in p and "source" in p
