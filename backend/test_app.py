import os, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["GB_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from fastapi.testclient import TestClient
import app as appmod

c = TestClient(appmod.app)
H = {"x-device-key": "terminal-demo-key"}


def tap(card, doc=1, headers=H):
    return c.post("/api/tap", json={"card_id": card, "doctor_id": doc}, headers=headers)


def test_root():
    r = c.get("/")
    assert r.status_code == 200 and r.json()["docs"] == "/docs"


def test_allowed():
    assert tap("04A1B2C3").json()["result"] == "allowed"


def test_expired():
    assert tap("04D4E5F6").json()["result"] == "expired"


def test_no_consent():
    assert tap("04778899").json()["result"] == "denied"


def test_wrong_doctor_denied():
    assert tap("04A1B2C3", doc=2).json()["result"] == "denied"


def test_unknown_card():
    assert tap("DEADBEEF").json()["result"] == "unknown_card"


def test_bad_device_key_rejected():
    assert tap("04A1B2C3", headers={"x-device-key": "wrong"}).status_code == 401
    assert tap("04A1B2C3", headers={}).status_code == 401


def test_summary_needs_consent():
    assert c.get("/api/patient/3/summary", params={"doctor_id": 1}).status_code == 403
    r = c.get("/api/patient/1/summary", params={"doctor_id": 1})
    assert r.status_code == 200 and len(r.json()["fields"]) == 3


def test_emergency_grant_and_log():
    assert c.get("/api/patient/3/summary", params={"doctor_id": 1}).status_code == 403
    assert c.post("/api/emergency", json={"patient_id": 3, "doctor_id": 1, "reason": "x"}, headers=H).status_code == 422
    r = c.post("/api/emergency", json={"patient_id": 3, "doctor_id": 1, "reason": "unconscious in ER"}, headers=H)
    assert r.status_code == 200
    assert c.get("/api/patient/3/summary", params={"doctor_id": 1}).status_code == 200
    assert any(x["result"] == "emergency_granted" for x in c.get("/api/log").json())


def test_withdraw_blocks_access():
    c.post("/api/consent/1/withdraw")
    assert tap("04A1B2C3").json()["result"] == "denied"


def test_deactivated_card():
    c.post("/api/card/04D4E5F6/deactivate")
    assert tap("04D4E5F6").json()["result"] == "unknown_card"


def test_every_tap_logged():
    n0 = len(c.get("/api/log", params={"limit": 500}).json())
    tap("04A1B2C3"); tap("DEADBEEF")
    assert len(c.get("/api/log", params={"limit": 500}).json()) == n0 + 2
