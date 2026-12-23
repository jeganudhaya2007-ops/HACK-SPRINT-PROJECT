"""Replaceable service layer for GeneBridge: OCR, multilingual extraction, referral readiness, PDF export."""
import io
import os
import re
import shutil
from datetime import datetime, timezone
from typing import Any

UNCLEAR_WARNING = (
    "Unable to confidently read this information. Please verify the original document with a healthcare professional."
)

# Simple, transparent offline keyword extractor supporting English, Tamil, Hindi & Tanglish.
# Never invents information and NEVER auto-confirms extracted items.
EXTRACTION_PATTERNS = [
    ("symptoms", r"(seizure|fits|staring|fever|cough|pain|weakness|tremor|rash|headache|вழப்பு|வலிப்பு|வலி|காய்ச்சல்|दौरे|बुखार|दर्द|valippu|kaichal)", "Symptom mention"),
    ("developmental_history", r"(speech delay|delayed speech|milestone|walking late|language delay|பேச்சு தாமதம்|நடப்பு|विकास|बोलने में देरी|speech|delay)", "Developmental history mention"),
    ("age_of_onset", r"(age\s+\d+|\d+\s*(year|yr|month|mo)s?\s*old|around\s+\d+|eppo start|தொடங்கின|शुरू)", "Reported onset / timing"),
    ("medication", r"(tab\.?|tablet|capsule|mg|ml|rx:|syrup|medicine|மாத்திரை|மருந்து|दवा|गोली)", "Medication mention (verify original)"),
    ("laboratory_investigations", r"(hba1c|ldl|hdl|cholesterol|cbc|mri|eeg|ct scan|blood test|பரிசோதனை|जांच|रिपोर्ट)", "Investigation mention"),
    ("genetic_test_information", r"(brca1|brca2|ldlr|cyp2c19|wes|wgs|karyotype|genetic test|dna|மரபணு|आनुवंशिक)", "Genetic test reference"),
    ("family_history", r"(family history|mother|father|aunt|uncle|sibling|grandfather|grandmother|குடும்ப|அம்மா|அப்பா|परिवार|माता|पिता)", "Family history mention"),
    ("hospital_visits", r"(hospital|admitted|emergency|er visit|discharge|மருத்துவமனை|अस्पताल)", "Hospitalization / visit mention"),
]

URGENT_KEYWORDS = re.compile(
    r"\b(unconscious|not breathing|chest pain|status epilepticus|severe bleeding|stroke|emergency)\b",
    re.IGNORECASE,
)


def detect_language_simple(text: str) -> str:
    if any("\u0B80" <= ch <= "\u0BFF" for ch in text):
        if any("a" <= ch.lower() <= "z" for ch in text):
            return "ta-en"
        return "ta"
    if any("\u0900" <= ch <= "\u097F" for ch in text):
        if any("a" <= ch.lower() <= "z" for ch in text):
            return "hi-en"
        return "hi"
    if re.search(r"\b(eppo|aachu|irukku|illai|enna|valippu|kaichal)\b", text, re.IGNORECASE):
        return "ta-en"
    return "en"


def extract_observations_from_text(text: str, source_location: str = "Input text") -> list[dict[str, Any]]:
    """Extract only explicitly written sentences matching known medical organization categories."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    segments = [s.strip() for s in re.split(r"[;\n\.।]+", cleaned) if s.strip()]
    results: list[dict[str, Any]] = []
    seen = set()
    for idx, seg in enumerate(segments, start=1):
        for category, pattern, label in EXTRACTION_PATTERNS:
            if re.search(pattern, seg, re.IGNORECASE):
                key = (category, seg.lower()[:100])
                if key in seen:
                    continue
                seen.add(key)
                results.append(
                    {
                        "category": category,
                        "extracted_value": f"{label}: {seg[:160]}",
                        "original_statement": seg[:500],
                        "source_location": f"{source_location} (segment {idx})",
                        "confidence": None,  # Never invent confidence scores
                        "verification_status": "needs_verification",
                    }
                )
    if not results:
        results.append(
            {
                "category": "symptoms",
                "extracted_value": f"Patient-reported note (manual review): {cleaned[:160]}",
                "original_statement": cleaned[:500],
                "source_location": source_location,
                "confidence": None,
                "verification_status": "needs_verification",
            }
        )
    return results


def validate_uploaded_file_bytes(content: bytes, ext: str) -> tuple[bool, str]:
    """Validate uploaded bytes against file extension so corrupted/empty/spoofed files fail clearly."""
    if not content:
        return False, "The uploaded file is empty (0 bytes)."
    ext = ext.lower()
    if ext == ".pdf":
        if not content.startswith(b"%PDF"):
            return False, "File does not appear to be a valid PDF (missing %PDF header)."
    elif ext in (".jpg", ".jpeg"):
        if not content.startswith(b"\xff\xd8\xff"):
            return False, "File does not appear to be a valid JPEG image."
    elif ext == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            return False, "File does not appear to be a valid PNG image."
    return True, ""


def parse_prescription_text(text: str) -> list[dict[str, Any]]:
    """Extract structured prescription candidates ONLY from explicitly written text.

    Never invents missing strength, dosage, frequency, or duration.
    Flags unclear/illegible lines honestly.
    """
    if not (text or "").strip():
        return []
    lines = [ln.strip() for ln in re.split(r"[\r\n]+", text) if ln.strip()]
    prescriber = ""
    rx_date = ""
    for ln in lines:
        m_doc = re.search(r"\b(Dr\.?\s*[A-Za-z][A-Za-z .]{1,40})", ln)
        if m_doc and not prescriber:
            prescriber = m_doc.group(1).strip()
        m_dt = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b", ln)
        if m_dt and not rx_date:
            rx_date = m_dt.group(1)

    med_line_re = re.compile(
        r"\b(tab\.?|tablet|cap\.?|capsule|syr\.?|syrup|inj\.?|drop|rx:?|mg|mcg|ml|gm|iu|od|bd|tds|qid|hs|sos|once daily|twice daily)\b",
        re.IGNORECASE,
    )
    strength_re = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|ml|g|gm|iu|%))\b", re.IGNORECASE)
    freq_re = re.compile(r"\b(OD|BD|BID|TDS|TID|QID|HS|SOS|Q\d+H|once\s+daily|twice\s+daily|thrice\s+daily|1-0-1|1-1-1|0-0-1|1-0-0)\b", re.IGNORECASE)
    dur_re = re.compile(r"\b(?:x|for)?\s*(\d+\s*(?:day|days|week|weeks|month|months|d))\b", re.IGNORECASE)
    dosage_re = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:tab|tablet|tablets|cap|capsule|capsules|drop|drops|tsp|ml))\b", re.IGNORECASE)

    results: list[dict[str, Any]] = []
    for ln in lines:
        if not med_line_re.search(ln):
            continue
        unclear = bool(re.search(r"(\?\?|unclear|illegible|\[unclear|unreadable|\*{2,})", ln, re.IGNORECASE))
        strength = strength_re.search(ln)
        freq = freq_re.search(ln)
        dur = dur_re.search(ln)
        dose = dosage_re.search(ln)

        # Extract medicine name segment as written (never guess)
        clean_name = re.sub(r"^\s*Rx\s*:?\s*", "", ln, flags=re.IGNORECASE).strip()
        clean_name = clean_name.split(" - ")[0][:100].strip() or "Unclear medicine name"

        missing_fields = []
        if not strength:
            missing_fields.append("strength")
        if not freq:
            missing_fields.append("frequency")
        if not dur:
            missing_fields.append("duration")

        warning = ""
        if unclear:
            warning = UNCLEAR_WARNING + " Confirm directly with the prescribing doctor or pharmacist."
        elif missing_fields:
            warning = f"Incomplete details ({', '.join(missing_fields)} not found in text). Confirm with the prescribing doctor or pharmacist."

        results.append(
            {
                "medicine_name": clean_name,
                "strength_as_written": strength.group(1) if strength else "",
                "dosage_as_written": dose.group(1) if dose else "",
                "frequency_as_written": freq.group(1) if freq else "",
                "duration_as_written": dur.group(1) if dur else "",
                "prescriber": prescriber,
                "prescription_date": rx_date,
                "clarity_warning": warning,
                "verification_status": "needs_verification",
                "raw_line": ln[:250],
            }
        )
    return results


def ocr_extract_document(file_path: str, mime_type: str) -> dict[str, str]:
    """Replaceable OCR layer.

    - Uses `pypdf` for embedded-text PDFs when available.
    - Uses `pytesseract` only if both Python package and `tesseract` binary exist.
    - Validates image readability via Pillow so corrupted images report clear errors.
    - Falls back honestly with UNCLEAR_WARNING and manual review prompt otherwise.
    """
    ext = os.path.splitext(file_path)[1].lower()
    if mime_type == "text/plain" or ext == ".txt":
        try:
            with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                txt = f.read().strip()
            return {"ocr_status": "completed", "ocr_engine": "plain_text", "ocr_text": txt[:12000], "ocr_warning": ""}
        except Exception as exc:
            return {"ocr_status": "failed", "ocr_engine": "plain_text", "ocr_text": "", "ocr_warning": f"{UNCLEAR_WARNING} ({exc})"}

    if mime_type == "application/pdf" or ext == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(file_path)
            if len(reader.pages) == 0:
                return {"ocr_status": "failed", "ocr_engine": "pypdf", "ocr_text": "", "ocr_warning": "PDF contains 0 readable pages."}
            pages = [(p.extract_text() or "").strip() for p in reader.pages[:25]]
            joined = "\n\n".join(f"[Page {i+1}]\n{t}" for i, t in enumerate(pages) if t)
            if joined:
                return {"ocr_status": "completed", "ocr_engine": "pypdf_text_layer", "ocr_text": joined[:16000], "ocr_warning": ""}
            return {
                "ocr_status": "needs_manual_entry",
                "ocr_engine": "pypdf_scanned_no_text_layer",
                "ocr_text": "",
                "ocr_warning": "Scanned PDF has no embedded text layer and Tesseract OCR is not installed on this server. " + UNCLEAR_WARNING,
            }
        except Exception as exc:
            return {"ocr_status": "failed", "ocr_engine": "pypdf", "ocr_text": "", "ocr_warning": f"Could not parse PDF ({exc}). " + UNCLEAR_WARNING}

    # Image files (.jpg, .jpeg, .png) — verify image is readable first
    try:
        from PIL import Image

        with Image.open(file_path) as im:
            im.verify()
    except Exception as exc:
        return {
            "ocr_status": "failed",
            "ocr_engine": "pillow_validation",
            "ocr_text": "",
            "ocr_warning": f"Image file appears corrupted or unreadable ({exc}). Upload a valid JPG/PNG image.",
        }

    if shutil.which("tesseract"):
        try:
            import pytesseract
            from PIL import Image

            txt = pytesseract.image_to_string(Image.open(file_path)).strip()
            if txt:
                return {"ocr_status": "completed", "ocr_engine": "tesseract", "ocr_text": txt[:16000], "ocr_warning": ""}
            return {"ocr_status": "needs_review", "ocr_engine": "tesseract", "ocr_text": "", "ocr_warning": UNCLEAR_WARNING}
        except Exception as exc:
            return {"ocr_status": "failed", "ocr_engine": "tesseract", "ocr_text": "", "ocr_warning": f"{UNCLEAR_WARNING} ({exc})"}

    return {
        "ocr_status": "needs_manual_entry",
        "ocr_engine": "ocr_unavailable_fallback",
        "ocr_text": "",
        "ocr_warning": "Image verified and saved securely. Tesseract OCR binary is not installed on this server, so automatic image text extraction is unavailable. " + UNCLEAR_WARNING + " Paste or enter the prescription/report text manually to extract structured items.",
    }


def evaluate_referral_readiness(
    profile_ext: dict | None,
    observations: list[dict],
    family_rows: list[dict],
    documents: list[dict],
    investigations: list[dict],
    answers: list[dict],
) -> dict[str, Any]:
    """Transparent, non-validated rule-based referral readiness engine.

    Uses CONFIRMED / REVIEWED observations ONLY. Never assigns disease probability or diagnosis.
    """
    confirmed_obs = [
        o for o in observations if o["verification_status"] in ("confirmed_by_patient", "edited_by_patient", "reviewed_by_professional")
    ]
    excluded_obs = [
        o for o in observations if o["verification_status"] not in ("confirmed_by_patient", "edited_by_patient", "reviewed_by_professional")
    ]
    answered_codes = {a["question_code"] for a in answers}

    contributed: list[str] = []
    missing: list[str] = []

    if confirmed_obs:
        contributed.append(f"{len(confirmed_obs)} verified observation(s) confirmed by patient/clinician")
    else:
        missing.append("No confirmed symptom or history observations yet")

    has_onset = any(o["category"] == "age_of_onset" for o in confirmed_obs) or "symptom_onset" in answered_codes
    if has_onset:
        contributed.append("Symptom onset timing documented")
    else:
        missing.append("Approximate age or date of symptom onset")

    has_family = any(f["verification_status"] in ("confirmed_by_patient", "reviewed_by_professional") for f in family_rows) or "family_history" in answered_codes
    if has_family:
        contributed.append("Family history addressed")
    else:
        missing.append("Family history (yes/no or details)")

    if documents or investigations:
        contributed.append(f"{len(documents)} document(s) and {len(investigations)} investigation entry/entries attached")
    else:
        missing.append("Supporting prescriptions, lab reports, or prior summaries (if available)")

    if profile_ext and (profile_ext.get("allergies") or "allergies" in answered_codes):
        contributed.append("Allergy status noted")
    else:
        missing.append("Allergy status (confirm known or none reported)")

    # Safety prompt check (NOT an urgency/triage algorithm)
    text_blob = " ".join(
        [profile_ext.get("current_concerns", "") if profile_ext else ""]
        + [o.get("original_statement", "") for o in observations]
    )
    safety_alert = bool(URGENT_KEYWORDS.search(text_blob))

    if len(confirmed_obs) >= 2 and len(missing) <= 1:
        status = "referral_summary_ready"
        label = "Referral summary ready"
        why = "Sufficient verified core information is organized for professional clinical review."
    elif confirmed_obs and missing:
        status = "additional_information_recommended"
        label = "Additional information recommended"
        why = "Some verified information is present, but key fields remain unanswered or unverified."
    else:
        status = "information_incomplete"
        label = "Information incomplete"
        why = "More patient-confirmed observations are needed before preparing a specialist referral summary."

    return {
        "status": status,
        "label": label,
        "prototype_notice": "Non-validated rule-based readiness check. NOT a diagnosis, risk score, or medical triage tool.",
        "why_this_result": why,
        "verified_information_contributed": contributed,
        "missing_information": missing,
        "excluded_unverified_count": len(excluded_obs),
        "excluded_note": "Unverified, rejected, or pending AI-extracted items are excluded from readiness evaluation.",
        "requires_professional_review": True,
        "safety_message": (
            "If you or the patient are experiencing potentially urgent symptoms (such as breathing difficulty, "
            "unconsciousness, or prolonged seizures), seek immediate help from a healthcare professional or local emergency services."
            if safety_alert
            else ""
        ),
    }


def _safe_pdf_text(text: Any) -> str:
    """Keep Latin-1 printable text cleanly rendered in built-in Helvetica PDF font."""
    s = str(text or "")
    return s.encode("latin-1", "replace").decode("latin-1")


def generate_summary_pdf(
    *,
    mode: str,
    patient: dict,
    profile_ext: dict | None,
    observations: list[dict],
    family_history: list[dict],
    timeline: list[dict],
    documents: list[dict],
    prescriptions: list[dict],
    investigations: list[dict],
    genomic_reports: list[dict],
    readiness: dict,
    references: list[dict],
    doctor_notes: list[dict],
    **_extra: Any,
) -> bytes:
    """Generate Patient Summary or Doctor Summary PDF using ReportLab."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"GeneBridge {mode.title()} Summary")
    styles = getSampleStyleSheet()
    story = []

    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    heading = "GeneBridge — Patient Summary" if mode == "patient" else "GeneBridge — Doctor Referral & Review Summary"
    story.append(Paragraph(_safe_pdf_text(heading), styles["Title"]))
    story.append(Paragraph(_safe_pdf_text(f"Generated (UTC): {ts} | Patient ID: #{patient.get('id')} | Name: {patient.get('full_name')}"), styles["Normal"]))
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            _safe_pdf_text(
                "DISCLAIMER: Synthetic prototype output. GeneBridge does NOT diagnose disease, prescribe treatment, "
                "or replace a qualified healthcare professional. Values are reported as entered or extracted and require "
                "independent professional verification."
            ),
            styles["Italic"],
        )
    )
    story.append(Spacer(1, 12))

    # Readiness
    story.append(Paragraph("Referral Preparation Status", styles["Heading2"]))
    story.append(Paragraph(_safe_pdf_text(f"Status: {readiness.get('label')} — {readiness.get('why_this_result')}"), styles["Normal"]))
    if readiness.get("missing_information"):
        story.append(Paragraph(_safe_pdf_text("Missing: " + "; ".join(readiness["missing_information"])), styles["Normal"]))
    story.append(Spacer(1, 10))

    if profile_ext:
        story.append(Paragraph("Profile & History Overview", styles["Heading2"]))
        for k, lbl in [
            ("preferred_language", "Preferred Language"),
            ("current_concerns", "Current Concerns"),
            ("past_history", "Past Medical History"),
            ("allergies", "Allergies (reported)"),
            ("birth_history", "Birth History"),
            ("developmental_milestones", "Developmental Milestones"),
            ("speech_development", "Speech Development"),
        ]:
            val = profile_ext.get(k)
            if val:
                story.append(Paragraph(_safe_pdf_text(f"<b>{lbl}:</b> {val}"), styles["Normal"]))
        story.append(Spacer(1, 10))

    # Observations
    obs_list = (
        [o for o in observations if o["verification_status"] in ("confirmed_by_patient", "edited_by_patient", "reviewed_by_professional")]
        if mode == "patient"
        else observations
    )
    story.append(Paragraph("Confirmed Observations" if mode == "patient" else "Structured Observations & Verification Status", styles["Heading2"]))
    if obs_list:
        for o in obs_list:
            line = f"[{o['verification_status']}] ({o['category']}) {o['extracted_value']} | Source: {o['source_type']} #{o.get('source_id') or '-'}"
            story.append(Paragraph(_safe_pdf_text(line), styles["Normal"]))
    else:
        story.append(Paragraph("No observations available.", styles["Normal"]))
    story.append(Spacer(1, 10))

    if mode == "doctor":
        story.append(Paragraph("Family History", styles["Heading2"]))
        if family_history:
            for f in family_history:
                story.append(Paragraph(_safe_pdf_text(f"{f['relationship']}: {f['condition_name']} (onset: {f.get('reported_age_onset') or 'N/A'}) [{f['verification_status']}]"), styles["Normal"]))
        else:
            story.append(Paragraph("None recorded.", styles["Normal"]))
        story.append(Spacer(1, 8))

        story.append(Paragraph("Prescriptions (As Documented)", styles["Heading2"]))
        for p in prescriptions:
            warn = f" | WARNING: {p['clarity_warning']}" if p.get("clarity_warning") else ""
            story.append(Paragraph(_safe_pdf_text(f"{p['medicine_name']} {p.get('strength_as_written','')} {p.get('frequency_as_written','')} ({p.get('duration_as_written','')}){warn}"), styles["Normal"]))
        if not prescriptions:
            story.append(Paragraph("None recorded.", styles["Normal"]))
        story.append(Spacer(1, 8))

        story.append(Paragraph("Investigations & Genomic Report References", styles["Heading2"]))
        for inv in investigations:
            story.append(Paragraph(_safe_pdf_text(f"{inv['test_name']}: {inv.get('value_as_written','')} {inv.get('unit','')} (Ref: {inv.get('reference_range','N/A')}) [{inv['verification_status']}]"), styles["Normal"]))
        for g in genomic_reports:
            story.append(Paragraph(_safe_pdf_text(f"{g['report_ref']} — {g['gene']} {g['variant']} ({g['classification']}) [{g['verification_status']}]"), styles["Normal"]))
        if not investigations and not genomic_reports:
            story.append(Paragraph("None recorded.", styles["Normal"]))
        story.append(Spacer(1, 8))

        story.append(Paragraph("Educational Clinical References (Non-Diagnostic)", styles["Heading2"]))
        for ref in references[:5]:
            story.append(Paragraph(_safe_pdf_text(f"{ref['stable_id']}: {ref['name']} ({ref['source_name']})"), styles["Normal"]))
        story.append(Spacer(1, 8))

        story.append(Paragraph("Professional Notes", styles["Heading2"]))
        for n in doctor_notes:
            story.append(Paragraph(_safe_pdf_text(f"[{n['section']} / {n['created_at']}] {n['content']}"), styles["Normal"]))
        if not doctor_notes:
            story.append(Paragraph("No professional notes added yet.", styles["Normal"]))
        story.append(Spacer(1, 8))

    story.append(Paragraph("Patient Timeline", styles["Heading2"]))
    for ev in timeline:
        story.append(Paragraph(_safe_pdf_text(f"{ev['event_date']} ({ev['date_precision']}) — [{ev['event_type']}] {ev['title']} [{ev['verification_status']}]"), styles["Normal"]))
    if not timeline:
        story.append(Paragraph("No timeline events recorded.", styles["Normal"]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("Documents Linked", styles["Heading2"]))
    for d in documents:
        story.append(Paragraph(_safe_pdf_text(f"#{d['id']} {d['display_name']} ({d['category']}, OCR: {d['ocr_status']})"), styles["Normal"]))
    if not documents:
        story.append(Paragraph("No documents uploaded.", styles["Normal"]))

    doc.build(story)
    return buf.getvalue()
