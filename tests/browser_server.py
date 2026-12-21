"""Isolated server for browser tests. Never use live API credentials."""
import os
from pathlib import Path
import sys
import tempfile

import uvicorn

ROOT = Path(__file__).resolve().parents[1]


def run():
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("Build frontend/dist before running the browser tests.")
    demo = "0" if os.environ.get("GUIDE_TEST_FULL") == "1" else "1"
    os.environ.update(NMC_DEMO=demo, DEEPSEEK_API_KEY="", DASHSCOPE_API_KEY="", PYTHON_DOTENV_DISABLED="1")
    sys.path.insert(0, str(ROOT))
    import backend

    with tempfile.TemporaryDirectory() as folder:
        backend.RUNTIME = Path(folder)
        from backend.main import app

        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("GUIDE_TEST_PORT", "18765")), access_log=False)


if __name__ == "__main__":
    run()
