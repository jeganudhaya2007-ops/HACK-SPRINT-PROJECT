# GenoSecure Simulation

This project provides **two** simulation options (both clearly distinguished from physical hardware):

1. **Software Simulation Console (Live, Backend-Connected)**
   - Start GenoSecure: `python backend/run_genosecure.py`
   - Open `http://127.0.0.1:8000/simulator`
   - Tests **Scenarios A–F** against the real FastAPI authorization engine.
   - Clearly labeled **`SIMULATED`** — NFC and biometric signals are simulated software inputs.

2. **Wokwi ESP32 Circuit Simulation (Browser)**
   - Open `https://wokwi.com/projects/new/esp32`
   - Paste `../wokwi/genebridge_sim.ino` (`#define SIM_MODE 1`)
   - Replace `diagram.json` with `../wokwi/diagram.json`
   - Install libraries from `../wokwi/libraries.txt`: `Adafruit SSD1306`, `Adafruit GFX Library`
   - Press **Play** and click the blue push button to cycle `allowed`, `expired`, `denied`.
   - *Honesty note:* Wokwi files are preserved and validated as JSON; simulation execution in Wokwi's browser UI must be performed by your team.
