"""GeneBridge Healthcare Intelligence Platform — Extended SQLite schema & 3 fictional demo cases.

Non-destructive: adds new tables alongside existing GenoSecure tables without modifying
or deleting existing records or legacy endpoints.
"""
from contextlib import closing
from datetime import timedelta

from .db import db, iso, now


def init_platform_db(seed: bool = True) -> None:
    with closing(db()) as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS patient_profiles_ext (
                patient_id INTEGER PRIMARY KEY,
                sex_optional TEXT DEFAULT '',
                preferred_language TEXT NOT NULL DEFAULT 'en',
                guardian_name TEXT DEFAULT '',
                guardian_relation TEXT DEFAULT '',
                guardian_phone TEXT DEFAULT '',
                allergies TEXT DEFAULT '',
                current_concerns TEXT DEFAULT '',
                past_history TEXT DEFAULT '',
                previous_diagnoses_reported TEXT DEFAULT '',
                hospitalizations TEXT DEFAULT '',
                procedures TEXT DEFAULT '',
                birth_history TEXT DEFAULT '',
                developmental_milestones TEXT DEFAULT '',
                speech_development TEXT DEFAULT '',
                motor_development TEXT DEFAULT '',
                learning_behavioral TEXT DEFAULT '',
                updated_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS family_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                relationship TEXT NOT NULL,
                condition_name TEXT NOT NULL,
                reported_age_onset TEXT DEFAULT '',
                source_text TEXT DEFAULT '',
                verification_status TEXT NOT NULL DEFAULT 'needs_verification',
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS voice_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                audio_filename TEXT DEFAULT '',
                audio_mime TEXT DEFAULT '',
                duration_sec REAL DEFAULT 0,
                detected_language TEXT DEFAULT 'en',
                original_transcript TEXT NOT NULL DEFAULT '',
                normalized_transcript TEXT NOT NULL DEFAULT '',
                confidence REAL,
                processing_status TEXT NOT NULL DEFAULT 'saved',
                engine_note TEXT DEFAULT '',
                consented_audio_storage INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                display_name TEXT NOT NULL,
                stored_filename TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                category TEXT NOT NULL DEFAULT 'other',
                document_date TEXT DEFAULT '',
                ocr_status TEXT NOT NULL DEFAULT 'pending',
                ocr_engine TEXT DEFAULT 'none',
                ocr_text TEXT DEFAULT '',
                ocr_warning TEXT DEFAULT '',
                archived INTEGER NOT NULL DEFAULT 0,
                deleted INTEGER NOT NULL DEFAULT 0,
                uploaded_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS prescriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                document_id INTEGER,
                medicine_name TEXT NOT NULL,
                strength_as_written TEXT DEFAULT '',
                dosage_as_written TEXT DEFAULT '',
                frequency_as_written TEXT DEFAULT '',
                duration_as_written TEXT DEFAULT '',
                prescriber TEXT DEFAULT '',
                prescription_date TEXT DEFAULT '',
                clarity_warning TEXT DEFAULT '',
                verification_status TEXT NOT NULL DEFAULT 'needs_verification',
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS investigations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                document_id INTEGER,
                investigation_type TEXT NOT NULL DEFAULT 'lab',
                test_name TEXT NOT NULL,
                value_as_written TEXT DEFAULT '',
                unit TEXT DEFAULT '',
                reference_range TEXT DEFAULT '',
                test_date TEXT DEFAULT '',
                lab_name TEXT DEFAULT '',
                finding_as_written TEXT DEFAULT '',
                clarity_warning TEXT DEFAULT '',
                verification_status TEXT NOT NULL DEFAULT 'needs_verification',
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                extracted_value TEXT NOT NULL,
                original_statement TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_id INTEGER,
                source_location TEXT DEFAULT '',
                confidence REAL,
                verification_status TEXT NOT NULL DEFAULT 'needs_verification',
                reviewed_by_doctor_id INTEGER,
                review_note TEXT DEFAULT '',
                edit_history_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS timeline_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                event_date TEXT NOT NULL,
                date_precision TEXT NOT NULL DEFAULT 'estimated',
                source_type TEXT DEFAULT 'manual',
                source_id INTEGER,
                verification_status TEXT NOT NULL DEFAULT 'needs_verification',
                deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS question_definitions (
                code TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                text_en TEXT NOT NULL,
                text_ta TEXT NOT NULL,
                text_hi TEXT NOT NULL,
                explain_en TEXT NOT NULL,
                explain_ta TEXT NOT NULL,
                explain_hi TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 10
            );

            CREATE TABLE IF NOT EXISTS patient_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                question_code TEXT NOT NULL,
                answer_choice TEXT NOT NULL,
                answer_text TEXT DEFAULT '',
                language TEXT NOT NULL DEFAULT 'en',
                source TEXT NOT NULL DEFAULT 'text',
                created_at TEXT NOT NULL,
                UNIQUE(patient_id, question_code),
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                FOREIGN KEY(question_code) REFERENCES question_definitions(code) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS medical_references (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_name TEXT NOT NULL,
                source_version TEXT NOT NULL,
                license_note TEXT NOT NULL,
                stable_id TEXT NOT NULL UNIQUE,
                entry_type TEXT NOT NULL,
                name TEXT NOT NULL,
                alt_names TEXT DEFAULT '',
                classification TEXT DEFAULT '',
                phenotypes TEXT DEFAULT '',
                hpo_ids TEXT DEFAULT '',
                inheritance TEXT DEFAULT '',
                gene_associations TEXT DEFAULT '',
                evidence_note TEXT DEFAULT '',
                source_url TEXT DEFAULT '',
                updated_date TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS referral_assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS doctor_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                section TEXT NOT NULL DEFAULT 'general',
                note_type TEXT NOT NULL DEFAULT 'clinical_note',
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                FOREIGN KEY(doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS access_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                FOREIGN KEY(patient_id) REFERENCES patients(id) ON DELETE CASCADE,
                FOREIGN KEY(doctor_id) REFERENCES doctors(id) ON DELETE CASCADE
            );
            """
        )

        if seed:
            _seed_questions(con)
            _seed_medical_references(con)
            _seed_demo_cases(con)
        con.commit()


def _seed_questions(con) -> None:
    if con.execute("SELECT 1 FROM question_definitions LIMIT 1").fetchone():
        return
    rows = [
        (
            "symptom_onset", "symptoms",
            "When did the main symptoms first begin (approximate age or date)?",
            "முக்கிய அறிகுறிகள் முதலில் எப்போது தொடங்கின (தோராயமான வயது அல்லது தேதி)?",
            "मुख्य लक्षण सबसे पहले कब शुरू हुए (अनुमानित आयु या तिथि)?",
            "Helps build an accurate timeline for the specialist. Mark as estimated if unsure.",
            "மருத்துவருக்கு துல்லியமான காலவரிசை உருவாக்க உதவுகிறது.",
            "विशेषज्ञ के लिए सटीक समयरेखा बनाने में मदद करता है।",
            1,
        ),
        (
            "family_history", "family_history",
            "Has anyone in the family reported similar symptoms or a genetic condition?",
            "குடும்பத்தில் யாருக்காவது இதே போன்ற அறிகுறிகள் அல்லது மரபணு நிலை உள்ளதா?",
            "क्या परिवार में किसी को समान लक्षण या आनुवंशिक स्थिति की जानकारी है?",
            "Sharing family patterns helps clinicians evaluate inherited possibilities.",
            "குடும்ப விவரங்கள் மருத்துவர் மதிப்பீட்டிற்கு உதவும்.",
            "पारिवारिक विवरण चिकित्सक के मूल्यांकन में सहायता करते हैं।",
            2,
        ),
        (
            "dev_milestones", "development",
            "Were early developmental milestones (walking, speaking) delayed?",
            "ஆரம்ப வளர்ச்சி மைல்கற்கள் (நடப்பு, பேச்சு) தாமதமாகினவா?",
            "क्या प्रारंभिक विकास के चरण (चलना, बोलना) में देरी हुई थी?",
            "Relevant for pediatric and rare-disease referral preparation.",
            "குழந்தை நல மற்றும் அரிய நோய் பரிந்துரைக்கு முக்கியமானது.",
            "बाल रोग और दुर्लभ रोग रेफरल की तैयारी के लिए महत्वपूर्ण।",
            3,
        ),
        (
            "prior_genetic_test", "investigations",
            "Has any previous genetic or molecular test been performed?",
            "முன்பு ஏதேனும் மரபணு அல்லது மூலக்கூறு பரிசோதனை செய்யப்பட்டதா?",
            "क्या पहले कोई आनुवंशिक या आणविक परीक्षण किया गया है?",
            "Avoids repeating investigations and organizes existing reports.",
            "முந்தைய பரிசோதனைகளை ஒருங்கிணைக்க உதவுகிறது.",
            "पिछली जांचों को व्यवस्थित करने में मदद करता है।",
            4,
        ),
        (
            "current_meds", "medications",
            "Is the patient currently taking any prescribed medicines or supplements?",
            "நோயாளி தற்போது ஏதேனும் மருந்துகள் அல்லது மாத்திரைகள் எடுத்துக் கொள்கிறாரா?",
            "क्या रोगी वर्तमान में कोई निर्धारित दवाएं ले रहा है?",
            "Document only what is currently taken as written on prescriptions.",
            "மருந்துச் சீட்டில் உள்ளபடி மட்டுமே பதிவு செய்யவும்.",
            "पर्चे में लिखी जानकारी के अनुसार ही दर्ज करें।",
            5,
        ),
        (
            "allergies", "safety",
            "Are there any known drug or food allergies reported?",
            "தெரிந்த மருந்து அல்லது உணவு ஒவ்வாமை ஏதேனும் உள்ளதா?",
            "क्या किसी दवा या भोजन से ज्ञात एलर्जी की जानकारी है?",
            "Important safety context for any clinical consultation.",
            "மருத்துவ ஆலோசனையின்போது முக்கிய பாதுகாப்பு தகவல்.",
            "किसी भी नैदानिक परामर्श के लिए महत्वपूर्ण सुरक्षा जानकारी।",
            6,
        ),
        (
            "hospital_visits", "history",
            "Have there been any prior hospitalizations or emergency visits related to these symptoms?",
            "இந்த அறிகுறிகளுக்காக முன்பு மருத்துவமனையில் அனுமதிக்கப்பட்டாரா?",
            "क्या इन लक्षणों के लिए पहले अस्पताल में भर्ती होना पड़ा था?",
            "Allows discharge summaries to be linked to the timeline.",
            "முந்தைய மருத்துவமனை அறிக்கைகளை இணைக்க உதவும்.",
            "डिस्चार्ज सारांश को समयरेखा से जोड़ने में मदद करता है।",
            7,
        ),
    ]
    con.executemany(
        "INSERT INTO question_definitions(code,category,text_en,text_ta,text_hi,explain_en,explain_ta,explain_hi,sort_order) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        rows,
    )


def _seed_medical_references(con) -> None:
    if con.execute("SELECT 1 FROM medical_references LIMIT 1").fetchone():
        return
    refs = [
        (
            "Human Phenotype Ontology (HPO)", "curated-starter-ref (verify latest release)", "HPO open ontology attribution required",
            "HP:0001250", "phenotype", "Seizure", "Epileptic seizure; Fits", "Neurologic abnormality",
            "Seizure episodes as clinically defined", "HP:0001250", "", "",
            "Starter phenotype reference identifier only. Always verify against the live HPO ontology release.",
            "https://hpo.jax.org/browse/term/HP:0001250", "2026-12-22",
        ),
        (
            "Human Phenotype Ontology (HPO)", "curated-starter-ref (verify latest release)", "HPO open ontology attribution required",
            "HP:0000750", "phenotype", "Delayed speech and language development", "Speech delay; Language delay", "Neurodevelopmental",
            "Delayed speech/language acquisition relative to age", "HP:0000750", "", "",
            "Starter phenotype reference identifier only. Not a diagnostic criterion on its own.",
            "https://hpo.jax.org/browse/term/HP:0000750", "2026-12-22",
        ),
        (
            "Human Phenotype Ontology (HPO)", "curated-starter-ref (verify latest release)", "HPO open ontology attribution required",
            "HP:0001263", "phenotype", "Global developmental delay", "Developmental delay", "Neurodevelopmental",
            "Delay in two or more developmental domains", "HP:0001263", "", "",
            "Educational reference prompt for specialist evaluation only.",
            "https://hpo.jax.org/browse/term/HP:0001263", "2026-12-22",
        ),
        (
            "Orphanet / NCBI MedGen", "curated-starter-ref (verify latest release)", "Attribution required (Orphanet CC-BY 4.0; NCBI public domain)",
            "ORPHA:180", "disease_ref", "Hereditary breast and ovarian cancer context (BRCA1/BRCA2 reference)", "HBOC", "Genetic predisposition reference",
            "Family history screening context", "", "Autosomal dominant (general reference)", "BRCA1, BRCA2",
            "Educational clinical reference — requires independent genetic counseling & professional assessment.",
            "https://www.orpha.net/", "2026-12-22",
        ),
        (
            "NCBI MedGen / ClinVar", "curated-starter-ref (verify latest release)", "NCBI public domain (verify live ClinVar classifications)",
            "MEDGEN:LDLR-REF", "gene_ref", "Familial hypercholesterolemia reference (LDLR)", "FH; LDLR-related lipid reference", "Cardiometabolic genetic reference",
            "Elevated LDL cholesterol reference context", "", "Reference varies by variant", "LDLR",
            "Do NOT interpret any individual variant without live ClinVar check and qualified professional review.",
            "https://www.ncbi.nlm.nih.gov/clinvar/", "2026-12-22",
        ),
        (
            "WHO ICD-11 / Clinical Terminology", "curated-starter-ref (verify latest release)", "WHO ICD attribution required",
            "ICD11:8A60-REF", "classification", "Epilepsy and seizure disorders (classification reference)", "Seizure disorder category", "Neurology",
            "Recurrent unprovoked seizures (broad category)", "HP:0001250", "", "",
            "High-level terminology reference only. Classification requires a qualified neurologist.",
            "https://icd.who.int/", "2026-12-22",
        ),
        (
            "NCBI MedGen / PharmGKB Context", "curated-starter-ref (verify latest release)", "Attribution required; verify current clinical guidelines",
            "GENE:CYP2C19-REF", "gene_ref", "CYP2C19 pharmacogenomic reference", "CYP2C19 star allele context", "Pharmacogenomics reference",
            "Drug metabolism variability reference context", "", "Pharmacogenomic trait", "CYP2C19",
            "Educational reference only. Never change or stop prescribed medications based on this prototype.",
            "https://www.ncbi.nlm.nih.gov/medgen/", "2026-12-22",
        ),
    ]
    con.executemany(
        """
        INSERT INTO medical_references(
            source_name, source_version, license_note, stable_id, entry_type, name,
            alt_names, classification, phenotypes, hpo_ids, inheritance, gene_associations,
            evidence_note, source_url, updated_date
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        refs,
    )


def _seed_demo_cases(con) -> None:
    if con.execute("SELECT 1 FROM patient_profiles_ext LIMIT 1").fetchone():
        return
    t = now()
    ts = iso(t)

    existing_ids = {r["id"] for r in con.execute("SELECT id FROM patients").fetchall()}
    if not {1, 2, 3}.issubset(existing_ids):
        return

    con.executemany(
        """
        INSERT INTO patient_profiles_ext(
            patient_id, sex_optional, preferred_language, guardian_name, guardian_relation, guardian_phone,
            allergies, current_concerns, past_history, previous_diagnoses_reported, hospitalizations,
            procedures, birth_history, developmental_milestones, speech_development, motor_development,
            learning_behavioral, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        [
            (
                1, "Not specified", "ta", "Suresh (fictional guardian)", "Father", "90000-10001",
                "None reported (synthetic)",
                "DEMO CASE 1: Early-onset brief staring/seizure-like episodes and speech delay reported by parent.",
                "Two outpatient visits documented (synthetic).",
                "No confirmed diagnosis — referred for specialist genetic/neurology review.",
                "1 short observation stay (synthetic, date approximate).",
                "Routine EEG noted in prior summary (synthetic).",
                "Full term, uncomplicated delivery reported (synthetic).",
                "Sitting at 7 months; walking at 16 months (parent-reported, synthetic).",
                "First single words reported around 24 months (needs clinician review).",
                "Mild coordination concern reported during school check.",
                "Attention concern noted by parent.",
                ts,
            ),
            (
                2, "Female", "en", "", "", "",
                "No known drug allergies reported (synthetic)",
                "DEMO CASE 2: Scattered records across 3 clinics; seeking organized lipid & family history review.",
                "Annual lipid panels and cardiology consultations at two facilities (synthetic).",
                "Elevated cholesterol noted verbally at previous visit (synthetic).",
                "None reported.",
                "Routine blood draws only.",
                "", "", "", "", "",
                ts,
            ),
            (
                3, "Male", "hi", "", "", "",
                "Penicillin rash suspected (needs verification — synthetic)",
                "DEMO CASE 3: Uploaded sample prescription and lab report containing one deliberately uncertain OCR line.",
                "Follow-up prescription after outpatient consultation (synthetic).",
                "Not specified.",
                "None reported.",
                "None reported.",
                "", "", "", "", "",
                ts,
            ),
        ],
    )

    con.executemany(
        "INSERT INTO family_history(patient_id, relationship, condition_name, reported_age_onset, source_text, verification_status, created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        [
            (1, "Maternal aunt", "Reported history of breast cancer screening (synthetic)", "45 yrs (estimated)", "Parent verbal statement", "confirmed_by_patient", ts),
            (2, "Father", "High cholesterol reported (synthetic)", "50 yrs (estimated)", "Patient intake text", "needs_verification", ts),
        ],
    )

    con.execute(
        """
        INSERT INTO voice_notes(
            patient_id, audio_filename, audio_mime, duration_sec, detected_language,
            original_transcript, normalized_transcript, confidence, processing_status,
            engine_note, consented_audio_storage, created_at, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            1, "", "", 12.0, "ta-en",
            "[DEMO SAMPLE] Symptoms eppo start aachu na around 2 years old; speech delay irukku, brief staring episodes noted.",
            "Parent reports symptoms began around age 2 with delayed speech and brief staring/seizure-like episodes (synthetic demo).",
            None, "demo_sample",
            "Synthetic demo transcript — no microphone audio processed for this seed entry.",
            0, ts, ts,
        ),
    )

    con.executemany(
        """
        INSERT INTO documents(
            id, patient_id, display_name, stored_filename, mime_type, size_bytes, category,
            document_date, ocr_status, ocr_engine, ocr_text, ocr_warning, archived, deleted, uploaded_at, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        [
            (
                1, 2, "Clinic_A_Consultation_2025_Synthetic.txt", "", "text/plain", 0, "consultation",
                "2025-11-10", "completed", "synthetic_demo_seed",
                "Synthetic consultation note: Elevated LDL cholesterol noted; follow up with family history and lifestyle review.",
                "", 0, 0, ts, ts,
            ),
            (
                2, 3, "Sample_Prescription_Uncertain_OCR_Synthetic.txt", "", "text/plain", 0, "prescription",
                "2026-10-04", "needs_review", "synthetic_demo_seed",
                "Rx: [UNCLEAR HANDWRITING — looks like 'Tab. Ato???? 10mg'] OD x 30 days. Prescriber: Dr. Demo (Synthetic).",
                "Unable to confidently read this information. Please verify the original document with a healthcare professional.",
                0, 0, ts, ts,
            ),
            (
                3, 3, "Sample_Lab_Report_Synthetic.txt", "", "text/plain", 0, "lab_report",
                "2026-10-05", "completed", "synthetic_demo_seed",
                "HbA1c: 5.7 % (Ref: 4.0 - 5.6 %) | Lab: Demo Diagnostic Lab | Date: 2026-10-05 (Synthetic).",
                "", 0, 0, ts, ts,
            ),
        ],
    )

    con.execute(
        """
        INSERT INTO prescriptions(
            patient_id, document_id, medicine_name, strength_as_written, dosage_as_written,
            frequency_as_written, duration_as_written, prescriber, prescription_date,
            clarity_warning, verification_status, created_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            3, 2, "Unclear handwritten name (verify original)", "10 mg (?)", "1 tablet (?)",
            "OD (once daily, as written)", "30 days", "Dr. Demo (Synthetic)", "2026-10-04",
            "Unable to confidently read this information. Please verify the original document with a healthcare professional.",
            "needs_verification", ts,
        ),
    )

    con.execute(
        """
        INSERT INTO investigations(
            patient_id, document_id, investigation_type, test_name, value_as_written,
            unit, reference_range, test_date, lab_name, finding_as_written,
            clarity_warning, verification_status, created_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            3, 3, "lab", "HbA1c", "5.7", "%", "4.0 - 5.6 %", "2026-10-05",
            "Demo Diagnostic Lab (Synthetic)", "Slightly above listed reference range (as reported, not a diagnosis).",
            "", "needs_verification", ts,
        ),
    )

    con.executemany(
        """
        INSERT INTO observations(
            patient_id, category, extracted_value, original_statement, source_type,
            source_id, source_location, confidence, verification_status, edit_history_json,
            created_at, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        [
            (
                1, "symptoms", "Brief staring / seizure-like episodes (HP:0001250 ref)",
                "Symptoms eppo start aachu na around 2 years old; brief staring episodes noted.",
                "voice_note", 1, "Transcript line 1", None, "confirmed_by_patient", "[]", ts, ts,
            ),
            (
                1, "developmental_history", "Delayed speech milestones (words ~24 months; HP:0000750 ref)",
                "speech delay irukku; first single words around 24 months",
                "voice_note", 1, "Transcript line 1", None, "confirmed_by_patient", "[]", ts, ts,
            ),
            (
                1, "age_of_onset", "Approximately 2 years old (estimated)",
                "around 2 years old",
                "voice_note", 1, "Transcript line 1", None, "needs_verification", "[]", ts, ts,
            ),
            (
                2, "laboratory_investigations", "Elevated LDL cholesterol noted (synthetic)",
                "Elevated LDL cholesterol noted; follow up with family history.",
                "document", 1, "Page 1", None, "confirmed_by_patient", "[]", ts, ts,
            ),
            (
                3, "medication", "Unclear handwritten prescription item — verify original",
                "Rx: [UNCLEAR HANDWRITING — looks like 'Tab. Ato???? 10mg'] OD x 30 days",
                "document", 2, "Page 1", None, "needs_verification", "[]", ts, ts,
            ),
            (
                3, "laboratory_investigations", "HbA1c: 5.7 % (Ref: 4.0 - 5.6 %)",
                "HbA1c: 5.7 % (Ref: 4.0 - 5.6 %)",
                "document", 3, "Page 1", None, "needs_verification", "[]", ts, ts,
            ),
        ],
    )

    con.executemany(
        """
        INSERT INTO timeline_events(
            patient_id, event_type, title, description, event_date, date_precision,
            source_type, source_id, verification_status, deleted, created_at, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        [
            (1, "symptom_onset", "First reported staring episodes", "Parent recalls onset around age 2 (synthetic).", "2000-04-01", "estimated", "voice_note", 1, "confirmed_by_patient", 0, ts, ts),
            (1, "investigation", "Routine EEG mentioned", "Documented in prior clinic summary (synthetic).", "2026-08-15", "estimated", "manual", None, "needs_verification", 0, ts, ts),
            (1, "patient_verification", "Verified speech & seizure observations", "Patient/guardian confirmed voice-extracted entries.", iso(t - timedelta(days=1))[:10], "confirmed", "observation", 1, "confirmed_by_patient", 0, ts, ts),
            (2, "consultation", "Clinic A consultation", "Initial review of lipid history (synthetic).", "2025-11-10", "confirmed", "document", 1, "confirmed_by_patient", 0, ts, ts),
            (2, "report_upload", "Uploaded scattered consultation note", "Synthetic file linked to timeline.", "2026-10-01", "confirmed", "document", 1, "needs_verification", 0, ts, ts),
            (3, "prescription", "Sample prescription (OCR uncertain)", "Contains illegible drug name requiring manual verification.", "2026-10-04", "confirmed", "document", 2, "needs_verification", 0, ts, ts),
            (3, "investigation", "HbA1c lab report", "5.7% as reported in synthetic document.", "2026-10-05", "confirmed", "document", 3, "needs_verification", 0, ts, ts),
        ],
    )
