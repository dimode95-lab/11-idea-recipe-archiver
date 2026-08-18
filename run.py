"""recipe-archiver 실행 진입점: python run.py [--fake] [--mock]"""
import os
import sys

if "--fake" in sys.argv:
    os.environ["RECIPE_ARCHIVER_FAKE"] = "1"
if "--mock" in sys.argv:
    os.environ["RECIPE_ARCHIVER_MODE"] = "mock"

import uvicorn  # noqa: E402
from app.config import load_config  # noqa: E402

if __name__ == "__main__":
    cfg = load_config()
    port = int(os.environ.get("RECIPE_ARCHIVER_PORT", cfg["port"]))
    print(f"* recipe-archiver: http://127.0.0.1:{port}")
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")
