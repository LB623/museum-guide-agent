from contextlib import asynccontextmanager, suppress
import asyncio
import json
import logging
import re

from fastapi import FastAPI, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import DATA, ROOT, MUSEUM, CATALOG_VERSION, cloud, is_demo
from .catalog import read_catalog
from .guide import Question, Visits, guide, housekeeping, souvenir
from .index import Index, IMAGES, TEXTS, decide
from .photos import MAX_FILE, crop_region, normalize
from .settings_api import router as settings_router
from .tour import router as tour_router


@asynccontextmanager
async def lifespan(app):
    state = app.state
    state.records = read_catalog()
    state.image_paths = {"/" + i.file for a in state.records.values() for i in a.images}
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


app = FastAPI(title=f"{MUSEUM}智能导览（课程设计）", lifespan=lifespan)
app.include_router(settings_router)
app.include_router(tour_router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "[::1]"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    from starlette.responses import JSONResponse
    if request.url.path.startswith("/images/") and request.url.path not in app.state.image_paths:
        return JSONResponse({"detail": "当前图录未收录这张图片。"}, 404)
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
    return {"mode": "demo" if is_demo() else "full", "museum": MUSEUM, "version": CATALOG_VERSION,
            "count": len(app.state.records), "configured": cloud.configured(),
            "images": bool(idx and idx.ready(IMAGES)), "passages": bool(idx and idx.ready(TEXTS)),
            "models": [cloud.EMBED_MODEL, cloud.CHAT_MODEL], "observed": cloud.observed_models()}


@app.get("/api/artifacts")
def artifacts(q: str = "", dynasty: str = "", category: str = ""):
    query = q.strip()
    return [a.card() for a in app.state.records.values()
            if (not dynasty or a.dynasty == dynasty) and (not category or a.category == category)
            and any(query in field for field in (a.name, a.period, a.category, a.dynasty, *a.aliases))]


@app.get("/api/artifacts/{key}")
def artifact(key: str):
    return record(key).detail()


def _examples():
    """Only the new manifest can opt an evaluation photograph into the UI."""
    manifest = DATA / "eval/cases.json"
    if not manifest.is_file():
        return
    for row in json.loads(manifest.read_bytes()):
        name = row.get("file", "")
        if row.get("example") is not True or not re.fullmatch(r"[\w.-]+\.(jpg|jpeg|webp|png)", name, re.I):
            continue
        for folder in (manifest.parent, DATA.parent / "eval"):
            path = folder / name
            if path.is_file() and path.resolve().parent == folder.resolve():
                yield path, row
                break


@app.get("/api/examples")
def examples():
    return [{"path": "/api/examples/" + path.name, "url": row["url"], "license": row["license"],
             "description": row["description"], "credit": row["credit"]} for path, row in _examples()]


@app.get("/api/examples/{filename}")
def example(filename: str):
    for path, _ in _examples():
        if path.name == filename:
            return FileResponse(path)
    raise HTTPException(404, "没有这个示例。")


class Selection(BaseModel):
    artifact_id: str


@app.post("/api/visits")
async def start(selection: Selection):
    key = record(selection.artifact_id).id
    return {"id": app.state.visits.add([key], key)}


class Comparison(BaseModel):
    artifact_ids: list[str] = Field(min_length=2, max_length=3)


@app.post("/api/comparisons")
async def compare(selection: Comparison):
    keys = [record(key).id for key in selection.artifact_ids]
    if len(set(keys)) != len(keys):
        raise HTTPException(422, "请选择两到三件不同的文物。")
    return {"id": app.state.visits.add([], keys[0], comparison=keys)}


class Souvenir(BaseModel):
    artifact_ids: list[str] = Field(min_length=1, max_length=128)


@app.post("/api/souvenir")
async def souvenir_text(selection: Souvenir):
    records = [record(key) for key in dict.fromkeys(selection.artifact_ids)]
    if not cloud.configured()["chat"]:
        raise HTTPException(503, "讲解模型未配置，请使用本地文案。")
    try:
        async with asyncio.timeout(15):
            return {"text": await souvenir(records, app.state.records)}
    except (TimeoutError, cloud.CloudError):
        raise HTTPException(503, "暂时无法生成纪念文字，请使用本地文案。") from None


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
        photo = await asyncio.to_thread(normalize, content)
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
                           "warning": item.warning})
    return {"status": status, "id": token, "candidates": candidates}


@app.post("/api/recognitions/{token}/confirm")
async def confirm(token: str, selection: Selection):
    visit = app.state.visits.get(token)
    if visit.selected or selection.artifact_id not in visit.choices:
        raise HTTPException(409, "只能确认本次识别返回的候选，请重新上传照片。")
    visit.selected = selection.artifact_id
    return {"id": token, "artifact_id": visit.selected}


def _views(visit, artifact, region):
    if not region:
        return [visit.photo] if visit.photo else []
    if visit.comparison:
        raise HTTPException(422, "请在单件文物的详情页圈选图片。")
    if region.image_id == "visitor":
        if not visit.photo:
            raise HTTPException(409, "当前会话没有实拍照片，请重新选择照片并识别。")
        photo = visit.photo
    else:
        image = next((i for i in artifact.images if i.id == region.image_id), None)
        if not image:
            raise HTTPException(422, "请圈选当前文物的图片。")
        try:
            # Do not remove transparent margins: the UI's coordinates include them.
            photo = normalize((DATA / image.file).read_bytes())
        except (OSError, ValueError):
            raise HTTPException(422, "无法读取该参考图，请换个角度或检查本地图片。") from None
    try:
        return [photo, crop_region(photo, region)]
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@app.post("/api/chat")
async def chat(body: Question):
    item = app.state.visits.get(body.id)
    if not item.selected or item.selected != body.artifact_id or item.busy:
        raise HTTPException(409, "请先确认当前藏品并等待上一轮讲解结束。")
    records = [record(key) for key in (item.comparison or (item.selected,))]
    original = item.original(body)
    if not cloud.configured()["chat"]:
        raise HTTPException(503, "请在设置页检查 DeepSeek 密钥。仍可阅读馆方资料。")
    item.busy = True
    try:
        region = original.region if original else body.region
        images = await asyncio.to_thread(_views, item, records[0], region)
    except (Exception, asyncio.CancelledError):
        item.busy = False
        raise
    return StreamingResponse(guide(item, body, records, app.state.index, original, images),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


app.mount("/images", StaticFiles(directory=DATA / "images", check_dir=False), name="images")
dist = ROOT / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="gallery")
