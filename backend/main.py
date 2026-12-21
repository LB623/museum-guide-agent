from contextlib import asynccontextmanager, suppress
import asyncio
import json
import logging

from fastapi import FastAPI, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import DATA, ROOT, cloud, is_demo
from .catalog import read_catalog
from .guide import Visits, guide, housekeeping
from .index import Index, IMAGES, TEXTS, decide
from .photos import MAX_FILE, normalize
from .settings_api import router as settings_router


@asynccontextmanager
async def lifespan(app):
    state = app.state
    state.records = read_catalog()
    state.visits = Visits()
    state.index = None
    try:
        state.index = Index(state.records)
    except Exception as error:
        logging.warning("向量库不可用，检查是否有另一个进程占用目录。%s", type(error).__name__)
    cleanup = asyncio.create_task(housekeeping(state.visits))
    try:
        yield
    finally:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup
        if state.index:
            state.index.close()


app = FastAPI(title="豫见 · 河南博物院智能导览", lifespan=lifespan)
app.include_router(settings_router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "[::1]"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    from starlette.responses import JSONResponse
    if is_demo() and request.url.path.startswith("/images/"):
        return JSONResponse({"detail": "精简模式仅提供展厅参考照片。"}, 404)
    if request.method != "GET":
        origin = request.headers.get("origin")
        if origin and origin != "http://" + request.headers.get("host", ""):
            return JSONResponse({"detail": "请通过本地导览页面操作。"}, 403)
        if int(request.headers.get("content-length", "0")) > MAX_FILE + 65536:
            return JSONResponse({"detail": "照片大小不能超过 10 MB。"}, 413)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/settings"):
        response.headers["Cache-Control"] = "no-store"
    return response


def require(name):
    idx = app.state.index
    if not idx or not idx.ready(name):
        raise HTTPException(503, "本地向量库尚未就绪，请完成建库并重启导览。仍可浏览馆藏。")
    return idx


def record(key):
    item = app.state.records.get(key)
    if not item:
        raise HTTPException(404, "未找到这件藏品。")
    return item


@app.get("/api/status")
def status():
    idx = app.state.index
    return {"mode": "demo" if is_demo() else "full",
            "count": len(app.state.records), "configured": cloud.configured(),
            "images": bool(idx and idx.ready(IMAGES)), "passages": bool(idx and idx.ready(TEXTS)),
            "models": [cloud.EMBED_MODEL, cloud.CHAT_MODEL], "observed": cloud.observed_models()}


@app.get("/api/artifacts")
def artifacts(q: str = "", dynasty: str = "", category: str = ""):
    query = q.strip()
    return [a.card() for a in app.state.records.values()
            if (not dynasty or a.dynasty == dynasty) and (not category or a.category == category)
            and any(query in field for field in (a.name, a.period, a.category, a.dynasty))]


@app.get("/api/artifacts/{key}")
def artifact(key: str):
    return record(key).detail()


# Only these public photographs are available in the sample picker. They go
# through the same upload route and retrieval as a visitor's own file.
EXAMPLES = ("pot-01.jpg", "henan-jin-2026.jpg", "nmc-owl.jpg", "ningxia-horse.jpg")


@app.get("/api/examples")
def examples():
    manifest = DATA / "eval/cases.json"
    if not manifest.exists():
        return []
    rows = {r["file"]: r for r in json.loads(manifest.read_bytes())}
    return [{"path": "/api/examples/" + name, "url": rows[name]["url"], "license": rows[name]["license"]}
            for name in EXAMPLES if name in rows and (manifest.parent / name).is_file()]


@app.get("/api/examples/{filename}")
def example(filename: str):
    if filename not in EXAMPLES or not (DATA / "eval" / filename).is_file():
        raise HTTPException(404, "没有这个示例。")
    return FileResponse(DATA / "eval" / filename)


class Selection(BaseModel):
    artifact_id: str


@app.post("/api/visits")
async def start(selection: Selection):
    key = record(selection.artifact_id).id
    return {"id": app.state.visits.add([key], key)}


@app.delete("/api/visits/{token}")
async def forget(token: str):
    app.state.visits.items.pop(token, None)
    return {"ok": True}


@app.post("/api/recognitions")
async def recognize(file: UploadFile):
    content = await file.read(MAX_FILE + 1)
    if len(content) > MAX_FILE:
        raise HTTPException(413, "照片大小不能超过 10 MB。")
    try:
        photo = normalize(content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    idx = require(IMAGES)
    try:
        vector = await cloud.embed(image=photo)
    except cloud.CloudError as exc:
        raise HTTPException(503, exc.message) from None
    try:
        status, keys = decide(idx.rank(vector))
    except Exception:
        raise HTTPException(503, "图片检索暂时不可用，请检查本地向量库。") from None
    selected = keys[0] if status == "matched" else None
    token = app.state.visits.add(keys, selected, photo) if keys else None
    candidates = []
    for key in keys:
        item = record(key)
        candidates.append({**item.card(), "dimensions": item.dimensions, "origin": item.origin,
                           "museum": "河南博物院", "warning": item.warning})
    return {"status": status, "id": token, "candidates": candidates}


@app.post("/api/recognitions/{token}/confirm")
async def confirm(token: str, selection: Selection):
    visit = app.state.visits.get(token)
    if visit.selected or selection.artifact_id not in visit.choices:
        raise HTTPException(409, "只能确认本次识别返回的候选，请重新上传照片。")
    visit.selected = selection.artifact_id
    return {"id": token, "artifact_id": visit.selected}


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: str
    artifact_id: str
    question: str = Field(min_length=1, max_length=500)


@app.post("/api/chat")
async def chat(body: Question):
    item = app.state.visits.get(body.id)
    if not item.selected or item.selected != body.artifact_id or item.busy:
        raise HTTPException(409, "请先确认当前藏品并等待上一轮讲解结束。")
    if not cloud.configured()["chat"]:
        raise HTTPException(503, "请在设置页检查 DeepSeek 密钥。仍可阅读馆方资料。")
    item.busy = True
    return StreamingResponse(guide(item, body.question, record(item.selected), app.state.index),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


app.mount("/images", StaticFiles(directory=DATA / "images", check_dir=False), name="images")
if (DATA / "eval/supplement").exists():
    app.mount("/eval/supplement", StaticFiles(directory=DATA / "eval/supplement"), name="supplement")
dist = ROOT / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="gallery")
