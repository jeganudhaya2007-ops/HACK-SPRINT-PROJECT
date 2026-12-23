"""Main FastAPI application for GenoSecure (API + Patient/Doctor/Simulator web UIs)."""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .db import init_db
from .platform_db import init_platform_db
from .routes_auth import router as auth_router
from .routes_device import router as device_router
from .routes_doctor import router as doctor_router
from .routes_patient import router as patient_router
from .routes_platform import router as platform_router

init_db(seed=True)
init_platform_db(seed=True)

app = FastAPI(
    title="GeneBridge Healthcare Intelligence Platform",
    description="Multilingual healthcare information organization, evidence-linked referral support, and NFC/biometric consent-driven record access (synthetic prototype).",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(patient_router)
app.include_router(doctor_router)
app.include_router(device_router)
app.include_router(platform_router)

FRONTEND_DIR = os.path.join(config.PROJECT_DIR, "frontend")
SIM_DIR = os.path.join(config.PROJECT_DIR, "simulation", "source")

if os.path.isdir(FRONTEND_DIR):
    app.mount("/static/frontend", StaticFiles(directory=FRONTEND_DIR), name="frontend-static")
if os.path.isdir(SIM_DIR):
    app.mount("/static/simulation", StaticFiles(directory=SIM_DIR), name="sim-static")


@app.get("/api/health", tags=["System"])
def health():
    return {
        "service": "GeneBridge",
        "status": "ok",
        "docs": "/docs",
        "languages": ["en", "ta", "hi", "ta-en"],
        "qr_workflow": False,
        "biometric_mode": "simulated_or_hardware_ready",
    }


@app.get("/", include_in_schema=False)
def portal():
    page = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.isfile(page):
        return FileResponse(page)
    return JSONResponse({"service": "GenoSecure API", "status": "ok", "docs": "/docs"})


@app.get("/patient", include_in_schema=False)
def patient_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "patient", "index.html"))


@app.get("/doctor", include_in_schema=False)
def doctor_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "doctor", "index.html"))


@app.get("/simulator", include_in_schema=False)
def simulator_page():
    return FileResponse(os.path.join(SIM_DIR, "index.html"))
