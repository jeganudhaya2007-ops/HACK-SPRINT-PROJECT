"""GeneBridge backend (Phase 2 prototype).
Fictional data only. The NFC card holds a random ID; this server decides access.
Run:  uvicorn app:app --host 0.0.0.0 --port 8000
"""
import os, sqlite3, secrets
from contextlib import closing
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("GB_DB", os.path.join(BASE_DIR, "genebridge.db"))
DEVICE_KEY = os.environ.get("GB_DEVICE_KEY", "terminal-demo-key")  # change for real use
EMERGENCY_MINUTES = 30

app = FastAPI(title="GeneBridge")


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.isoformat(timespec="seconds")


def init_db(seed=True):
    with closing(db()) as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE IF NOT EXISTS cards(card_id TEXT PRIMARY KEY, patient_id INTEGER, active INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS doctors(id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE IF NOT EXISTS consents(id INTEGER PRIMARY KEY, patient_id INTEGER, doctor_id INTEGER,
            purpose TEXT, starts TEXT, ends TEXT, withdrawn INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS report_fields(id INTEGER PRIMARY KEY, patient_id INTEGER, field TEXT,
            value TEXT, status TEXT);  -- status: extracted | patient_confirmed | clinician_reviewed
        CREATE TABLE IF NOT EXISTS access_log(id INTEGER PRIMARY KEY, ts TEXT, card_id TEXT, patient_id INTEGER,
            doctor_id INTEGER, result TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS emergency(id INTEGER PRIMARY KEY, patient_id INTEGER, doctor_id INTEGER,
            reason TEXT, expires TEXT);
        """)
        if seed and not con.execute("SELECT 1 FROM patients").fetchone():
            t = now()
            con.execute("INSERT INTO patients VALUES(1,'Arun (fictional)'),(2,'Meena (fictional)'),(3,'Karthik (fictional)')")
            con.execute("INSERT INTO doctors VALUES(1,'Dr. Priya (fictional)'),(2,'Dr. Ravi (fictional)')")
            # three test cards: allowed, expired, no consent
            con.execute("INSERT INTO cards VALUES('04A1B2C3',1,1),('04D4E5F6',2,1),('04778899',3,1)")
            con.execute("INSERT INTO consents(patient_id,doctor_id,purpose,starts,ends) VALUES(?,?,?,?,?)",
                        (1, 1, "consultation", iso(t - timedelta(hours=1)), iso(t + timedelta(days=1))))
            con.execute("INSERT INTO consents(patient_id,doctor_id,purpose,starts,ends) VALUES(?,?,?,?,?)",
                        (2, 1, "consultation", iso(t - timedelta(days=2)), iso(t - timedelta(days=1))))
            con.executemany("INSERT INTO report_fields(patient_id,field,value,status) VALUES(?,?,?,?)", [
                (1, "Gene (as reported)", "BRCA2", "patient_confirmed"),
                (1, "Variant (as reported)", "c.5946delT", "clinician_reviewed"),
                (1, "Classification (as reported)", "Pathogenic", "extracted"),
            ])
        con.commit()


init_db()


def check_device(key):
    if not secrets.compare_digest(key or "", DEVICE_KEY):
        raise HTTPException(401, "bad device key")


def log(con, card_id, patient_id, doctor_id, result, reason=""):
    con.execute("INSERT INTO access_log(ts,card_id,patient_id,doctor_id,result,reason) VALUES(?,?,?,?,?,?)",
                (iso(now()), card_id, patient_id, doctor_id, result, reason))


@app.get("/")
def root():
    return {"service": "GeneBridge API", "status": "ok", "docs": "/docs"}


class Tap(BaseModel):
    card_id: str
    doctor_id: int


@app.post("/api/tap")
def tap(body: Tap, x_device_key: str = Header(None)):
    """Called by the ESP32. Returns allowed | denied | expired | unknown_card."""
    check_device(x_device_key)
    card_id = body.card_id.strip().upper()
    with closing(db()) as con:
        card = con.execute("SELECT * FROM cards WHERE card_id=?", (card_id,)).fetchone()
        if not card or not card["active"]:
            log(con, card_id, None, body.doctor_id, "unknown_card")
            con.commit()
            return {"result": "unknown_card", "message": "CARD NOT VALID"}
        pid = card["patient_id"]
        t = iso(now())
        rows = con.execute("SELECT * FROM consents WHERE patient_id=? AND doctor_id=? AND withdrawn=0",
                           (pid, body.doctor_id)).fetchall()
        if any(r["starts"] <= t <= r["ends"] for r in rows):
            result, msg = "allowed", "ACCESS ALLOWED"
        elif rows:
            result, msg = "expired", "CONSENT EXPIRED"
        else:
            result, msg = "denied", "NO CONSENT"
        log(con, card_id, pid, body.doctor_id, result)
        con.commit()
        return {"result": result, "message": msg}


@app.get("/api/patient/{patient_id}/summary")
def summary(patient_id: int, doctor_id: int):
    """Doctor dashboard data. Re-checks consent (or an active emergency grant) on every call."""
    with closing(db()) as con:
        t = iso(now())
        ok = any(r["starts"] <= t <= r["ends"] for r in con.execute(
            "SELECT * FROM consents WHERE patient_id=? AND doctor_id=? AND withdrawn=0", (patient_id, doctor_id)))
        emer = con.execute("SELECT 1 FROM emergency WHERE patient_id=? AND doctor_id=? AND expires>=?",
                           (patient_id, doctor_id, t)).fetchone()
        if not (ok or emer):
            log(con, "", patient_id, doctor_id, "denied", "summary request")
            con.commit()
            raise HTTPException(403, "no consent")
        p = con.execute("SELECT name FROM patients WHERE id=?", (patient_id,)).fetchone()
        if not p:
            raise HTTPException(404, "patient not found")
        fields = [dict(r) for r in con.execute(
            "SELECT field,value,status FROM report_fields WHERE patient_id=?", (patient_id,))]
        log(con, "", patient_id, doctor_id, "summary_viewed", "emergency" if emer and not ok else "consent")
        con.commit()
        return {"patient": p["name"], "fields": fields,
                "note": "Values are as reported in the document. This is not a diagnosis."}


class Emergency(BaseModel):
    patient_id: int
    doctor_id: int
    reason: str


@app.post("/api/emergency")
def emergency(body: Emergency, x_device_key: str = Header(None)):
    check_device(x_device_key)
    if len(body.reason.strip()) < 5:
        raise HTTPException(422, "reason required")
    with closing(db()) as con:
        exp = iso(now() + timedelta(minutes=EMERGENCY_MINUTES))
        con.execute("INSERT INTO emergency(patient_id,doctor_id,reason,expires) VALUES(?,?,?,?)",
                    (body.patient_id, body.doctor_id, body.reason, exp))
        log(con, "", body.patient_id, body.doctor_id, "emergency_granted", body.reason)
        con.commit()
        return {"expires": exp}


@app.post("/api/consent/{patient_id}/withdraw")
def withdraw(patient_id: int):
    with closing(db()) as con:
        con.execute("UPDATE consents SET withdrawn=1 WHERE patient_id=?", (patient_id,))
        log(con, "", patient_id, None, "consent_withdrawn")
        con.commit()
        return {"ok": True}


@app.post("/api/card/{card_id}/deactivate")
def deactivate(card_id: str):
    cid = card_id.strip().upper()
    with closing(db()) as con:
        con.execute("UPDATE cards SET active=0 WHERE card_id=?", (cid,))
        log(con, cid, None, None, "card_deactivated")
        con.commit()
        return {"ok": True}


@app.get("/api/log")
def get_log(limit: int = 50):
    with closing(db()) as con:
        return [dict(r) for r in con.execute("SELECT * FROM access_log ORDER BY id DESC LIMIT ?", (limit,))]


if __name__ == "__main__":
    import uvicorn
    print("GeneBridge API running at http://127.0.0.1:8000 (docs: http://127.0.0.1:8000/docs)")
    uvicorn.run(app, host="0.0.0.0", port=8000)
