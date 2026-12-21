"""Isolated demo server for the browser tests. Never use live API credentials."""
import os
from pathlib import Path
import sys
import tempfile

import uvicorn
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[1]


def run():
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("Build frontend/dist before running the browser tests.")
    os.environ.update(NMC_DEMO="1", DEEPSEEK_API_KEY="", DASHSCOPE_API_KEY="", PYTHON_DOTENV_DISABLED="1")
    sys.path.insert(0, str(ROOT))
    import backend

    with tempfile.TemporaryDirectory() as folder:
        backend.RUNTIME = Path(folder)
        from backend.main import app

        # The browser protocol may omit file parts from intercepted multipart
        # requests. Verify the actual bytes on the receiving end instead.
        @app.middleware("http")
        async def verify_upload(request, call_next):
            if request.method == "POST" and request.url.path == "/api/recognitions":
                async with request.form() as form:
                    photo = await form["file"].read()
                expected = (backend.ROOT / "data/eval/henan-owl-2021.jpg").read_bytes()
                if photo != expected:
                    return JSONResponse({"detail": "收到的文件不是最后选中的照片。"}, 400)
                return JSONResponse({"status": "unmatched", "id": None, "candidates": []})
            return await call_next(request)

        uvicorn.run(app, host="127.0.0.1", port=18765, access_log=False)


if __name__ == "__main__":
    run()
