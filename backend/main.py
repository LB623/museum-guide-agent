from contextlib import asynccontextmanager, suppress
import asyncio
import logging

from fastapi import FastAPI, Form, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import DATA, ROOT, cloud, is_demo
from .catalog import MUSEUM, read_catalog
from .guide import Visits, guide, housekeeping
from .image_build import ImageBuild
from .index import Index, IMAGES, TEXTS, decide
from .local import LocalIndex
from .photos import MAX_FILE, normalize
from .settings_api import router as settings_router


@asynccontextmanager
async def lifespan(app):
    state = app.state
    state.records = read_catalog()
    state.visits = Visits()
    state.local = await asyncio.to_thread(LocalIndex, state.records, DATA)
    state.gallery = {image.file for image in state.local.refs}
    state.index = None
    try:
        state.index = Index(state.records)
    except Exception as error:
        logging.warning("向量库不可用，检查是否有另一个进程占用目录。%s", type(error).__name__)
    state.image_build = ImageBuild(state.index, len(state.gallery))
    cleanup = asyncio.create_task(housekeeping(state.visits))
    try:
        yield
    finally:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup
        await state.image_build.close()
        if state.index:
            state.index.close()


app = FastAPI(title=f"{MUSEUM}智能导览", lifespan=lifespan)
app.include_router(settings_router)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "[::1]"])


@app.middleware("http")
async def local_only(request: Request, call_next):
    from starlette.responses import JSONResponse
    if request.url.path.startswith("/nmc/") and request.url.path[1:] not in app.state.gallery:
        return JSONResponse({"detail": "当前馆藏没有这张照片。"}, 404)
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


def record(key):
    item = app.state.records.get(key)
    if not item:
        raise HTTPException(404, "未找到这件藏品。")
    return item


@app.get("/api/status")
def status():
    idx = app.state.index
    return {"mode": "demo" if is_demo() else "full",
            "museum": MUSEUM, "local": True,
            "semantic": bool(idx and idx.ready(IMAGES) and cloud.configured()["embedding"]),
            "image_model": cloud.EMBED_MODEL, "image_dimension": cloud.DIMENSION,
            "photo_count": len(app.state.gallery),
            "part_count": sum(len(a.parts) for a in app.state.records.values()),
            "count": len(app.state.records), "configured": cloud.configured(),
            "images": bool(idx and idx.ready(IMAGES)), "passages": bool(idx and idx.ready(TEXTS)),
            "models": [cloud.EMBED_MODEL, cloud.CHAT_MODEL], "observed": cloud.observed_models()}


@app.get("/api/index/images")
async def image_index_progress():
    return app.state.image_build.snapshot()


@app.post("/api/index/images")
async def start_image_index(request: Request):
    # The browser must opt in via a non-simple request on this loopback origin.
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json" and request.headers.get("x-requested-with") != "guide":
        raise HTTPException(415, "请通过本机设置页计算图像向量。")
    return app.state.image_build.start()


@app.get("/api/artifacts")
def artifacts(q: str = "", dynasty: str = "", category: str = "", material: str = ""):
    return [a.card() for a in app.state.records.values()
            if (not dynasty or a.dynasty == dynasty) and (not category or a.category == category)
            and (not material or a.material == material or material in a.material.split("、"))
            and a.matches(q)]


@app.get("/api/artifacts/{key}")
def artifact(key: str):
    return record(key).detail()


@app.get("/api/examples")
def examples():
    items = []
    for item in list(app.state.records.values())[:2]:
        for ref in (item.images[0], item.parts[0]):
            items.append({"name": item.name + " · " + getattr(ref, "name", "整体"),
                          "path": "/api/examples/" + ref.file.split("/")[-1], "license": ref.caption,
                          "url": getattr(ref, "url", item.passages[0].url)})
    return items


@app.get("/api/examples/{filename}")
def example(filename: str):
    if "/api/examples/" + filename not in {item["path"] for item in examples()}:
        raise HTTPException(404, "没有这个示例。")
    return FileResponse(DATA / "nmc" / filename)


class Selection(BaseModel):
    artifact_id: str
    part_id: str | None = None


def check_part(key, part_id):
    if part_id is not None and not record(key).part(part_id):
        raise HTTPException(422, "部位与当前藏品不符。")


@app.post("/api/visits")
async def start(selection: Selection):
    key = record(selection.artifact_id).id
    check_part(key, selection.part_id)
    return {"id": app.state.visits.add([key], key, parts={key: selection.part_id})}


@app.delete("/api/visits/{token}")
async def forget(token: str):
    app.state.visits.items.pop(token, None)
    return {"ok": True}


@app.post("/api/recognitions")
async def recognize(file: UploadFile, allow_cloud: bool = Form(True)):
    content = await file.read(MAX_FILE + 1)
    if len(content) > MAX_FILE:
        raise HTTPException(413, "照片大小不能超过 10 MB。")
    try:
        photo = await asyncio.to_thread(normalize, content)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    idx = app.state.index
    engine, notice = "local", None
    if allow_cloud and idx and idx.ready(IMAGES) and cloud.configured()["embedding"]:
        try:
            ranks, parts = idx.rank_images(await cloud.embed(image=photo))
            status, keys = decide(ranks)
            engine = "qwen"
        except cloud.CloudError as exc:
            notice = exc.message + " 本次已改用本地特征匹配。"
        except Exception:
            notice = "图像向量检索暂不可用，本次已改用本地特征匹配。"
    if engine == "local":
        status, keys, parts = await asyncio.to_thread(app.state.local.recognize, photo)
    elif keys and not parts.get(keys[0]):
        # Resolve a near tie between overlapping parts of the same Qwen hit.
        check, objects, detail = await asyncio.to_thread(app.state.local.recognize, photo)
        if check == "matched" and objects == [keys[0]]:
            parts[keys[0]] = detail.get(keys[0])
    selected = keys[0] if status == "matched" else None
    token = app.state.visits.add(keys, selected, photo, parts) if keys else None
    candidates = []
    for key in keys:
        item = record(key)
        part = item.part(parts.get(key))
        candidates.append({**item.card(), "dimensions": item.dimensions, "origin": item.origin,
                           "part": part.detail() if part else None, "warning": item.warning})
    return {"status": status, "id": token, "candidates": candidates, "engine": engine, "notice": notice}


@app.post("/api/recognitions/{token}/confirm")
async def confirm(token: str, selection: Selection):
    visit = app.state.visits.get(token)
    if visit.selected or selection.artifact_id not in visit.choices:
        raise HTTPException(409, "只能确认本次识别返回的候选，请重新上传照片。")
    if selection.part_id is not None and selection.part_id != visit.parts.get(selection.artifact_id):
        raise HTTPException(409, "此部位不是本次识别的候选。")
    visit.selected = selection.artifact_id
    return {"id": token, "artifact_id": visit.selected, "part_id": visit.parts.get(visit.selected)}


class Question(Selection):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: str
    question: str = Field(min_length=1, max_length=500)


@app.post("/api/chat")
async def chat(body: Question):
    item = app.state.visits.get(body.id)
    if not item.selected or item.selected != body.artifact_id or item.busy:
        raise HTTPException(409, "请先确认当前藏品并等待上一轮讲解结束。")
    if "part_id" in body.model_fields_set:
        check_part(item.selected, body.part_id)
        item.parts[item.selected] = body.part_id
    item.busy = True
    return StreamingResponse(guide(item, body.question, record(item.selected), app.state.index),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


app.mount("/nmc", StaticFiles(directory=DATA / "nmc", check_dir=False), name="nmc")
dist = ROOT / "frontend" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="gallery")
