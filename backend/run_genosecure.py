"""Run the full GenoSecure platform (API + Patient Dashboard + Doctor Dashboard + Simulator)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from genosecure.main import app  # noqa: E402

if __name__ == "__main__":
    import uvicorn

    print("GenoSecure running:")
    print("  Portal:            http://127.0.0.1:8000/")
    print("  Patient Dashboard: http://127.0.0.1:8000/patient")
    print("  Doctor Dashboard:  http://127.0.0.1:8000/doctor")
    print("  Simulator Console: http://127.0.0.1:8000/simulator")
    print("  API Docs:          http://127.0.0.1:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)
