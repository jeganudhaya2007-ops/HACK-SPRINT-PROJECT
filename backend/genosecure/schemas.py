"""Pydantic request validation schemas for GenoSecure."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class PatientRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=6, max_length=128)
    phone: str = Field(default="", max_length=30)
    dob: str = Field(default="", max_length=20)
    card_id: Optional[str] = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class AccessRequestCreate(BaseModel):
    patient_id: int
    scope: str = Field(default="medical,genomic", max_length=60)
    purpose: str = Field(min_length=3, max_length=200)
    duration_minutes: int = Field(default=60, ge=5, le=1440)


class ConsentDecision(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=200)


class CardToggle(BaseModel):
    active: bool


class CardAdd(BaseModel):
    card_id: str = Field(min_length=4, max_length=32)
    label: str = Field(default="Patient NFC Card", max_length=80)


class TapRequest(BaseModel):
    card_id: str = Field(min_length=1, max_length=64)
    doctor_id: int
    biometric_verified: Optional[bool] = None
    biometric_mode: Literal["simulated", "hardware", "not_provided"] = "not_provided"


class DeviceVerifyRequest(BaseModel):
    card_id: str = Field(min_length=1, max_length=64)
    doctor_id: int
    request_id: Optional[int] = None
    biometric_verified: bool = False
    biometric_mode: Literal["simulated", "hardware"] = "simulated"


class EmergencyRequest(BaseModel):
    patient_id: int
    doctor_id: int
    reason: str = Field(min_length=5, max_length=300)


class SimulationRunRequest(BaseModel):
    scenario: Literal["A", "B", "C", "D", "E", "F"]
