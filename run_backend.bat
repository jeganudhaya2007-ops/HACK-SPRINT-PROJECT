@echo off
cd /d "%~dp0backend"
echo Starting GenoSecure Full Platform...
echo   Portal:            http://127.0.0.1:8000/
echo   Patient Dashboard: http://127.0.0.1:8000/patient
echo   Doctor Dashboard:  http://127.0.0.1:8000/doctor
echo   Simulator Console: http://127.0.0.1:8000/simulator
echo   API Docs:          http://127.0.0.1:8000/docs
python run_genosecure.py
pause
