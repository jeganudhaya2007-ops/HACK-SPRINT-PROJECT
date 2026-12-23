"""Password hashing, signed bearer tokens, device auth, and replay protection.

Uses Python standard library only (scrypt + HMAC-SHA256 + secrets.compare_digest)
so there are no brittle native crypto dependencies on Python 3.13.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
from contextlib import closing
from typing import Optional

from fastapi import Depends, Header, HTTPException

from . import config
from .db import db, iso, now


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def hash_device_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(data + pad)


def create_access_token(user_id: int, role: str, email: str, name: str) -> str:
    iat = int(time.time())
    payload = {
        "sub": user_id,
        "role": role,
        "email": email,
        "name": name,
        "iat": iat,
        "exp": iat + config.TOKEN_TTL_SECONDS,
        "jti": secrets.token_hex(8),
    }
    body = _b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(config.TOKEN_SECRET.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64url(sig)}"


def decode_access_token(token: str) -> dict:
    try:
        body, sig_b64 = token.split(".", 1)
        expected = hmac.new(config.TOKEN_SECRET.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
        actual = _b64url_decode(sig_b64)
        if not hmac.compare_digest(actual, expected):
            raise ValueError("bad signature")
        payload = json.loads(_b64url_decode(body).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            raise ValueError("token expired")
        if payload.get("role") not in ("patient", "doctor"):
            raise ValueError("invalid role")
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired authentication token")


def get_optional_user(authorization: Optional[str] = Header(None)) -> Optional[dict]:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authorization header must use Bearer token")
    return decode_access_token(parts[1].strip())


def get_current_user(user: Optional[dict] = Depends(get_optional_user)) -> dict:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def require_patient(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "patient":
        raise HTTPException(status_code=403, detail="Patient access required")
    return user


def require_doctor(user: dict = Depends(get_current_user)) -> dict:
    if user["role"] != "doctor":
        raise HTTPException(status_code=403, detail="Doctor access required")
    return user


def verify_device_key(x_device_key: Optional[str] = Header(None), x_device_id: Optional[str] = Header(None)) -> str:
    """Validate device credentials against the devices table (constant-time comparison)."""
    if not x_device_key:
        raise HTTPException(status_code=401, detail="Missing x-device-key header")
    incoming_hash = hash_device_key(x_device_key)
    with closing(db()) as con:
        if x_device_id:
            row = con.execute("SELECT * FROM devices WHERE device_id=? AND active=1", (x_device_id,)).fetchone()
            if not row or not secrets.compare_digest(row["key_hash"], incoming_hash):
                raise HTTPException(status_code=401, detail="Invalid device credentials")
            con.execute("UPDATE devices SET last_seen_at=? WHERE device_id=?", (iso(now()), row["device_id"]))
            con.commit()
            return row["device_id"]
        rows = con.execute("SELECT * FROM devices WHERE active=1").fetchall()
        for row in rows:
            if secrets.compare_digest(row["key_hash"], incoming_hash):
                con.execute("UPDATE devices SET last_seen_at=? WHERE device_id=?", (iso(now()), row["device_id"]))
                con.commit()
                return row["device_id"]
    raise HTTPException(status_code=401, detail="Invalid device key")


def check_and_record_nonce(con, nonce: Optional[str], device_id: str) -> None:
    """Reject replayed device requests when x-request-nonce is supplied."""
    if not nonce:
        return
    clean = nonce.strip()
    if len(clean) < 4 or len(clean) > 128:
        raise HTTPException(status_code=400, detail="Invalid request nonce length")
    exists = con.execute("SELECT 1 FROM used_nonces WHERE nonce=?", (clean,)).fetchone()
    if exists:
        con.execute(
            "INSERT INTO access_log(ts,actor_role,actor_id,card_id,patient_id,doctor_id,device_id,result,reason) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (iso(now()), "device", None, "", None, None, device_id, "replay_rejected", f"reused nonce {clean[:16]}"),
        )
        con.commit()
        raise HTTPException(status_code=409, detail="Replayed request nonce rejected")
    con.execute(
        "INSERT INTO used_nonces(nonce, device_id, created_at) VALUES(?,?,?)",
        (clean, device_id, iso(now())),
    )
