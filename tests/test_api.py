"""隔离的 API 集成测试。真实 SQLite、Qdrant、图片归一化与 ASGI，两个云端用测试替身。"""

import asyncio
import base64
import json
from contextlib import asynccontextmanager
from functools import partial
from hashlib import sha256
from io import BytesIO

import httpx
import pytest
from PIL import Image
from starlette.datastructures import State

from backend import catalog, cloud, index, main


pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def photo(color):
    buffer = BytesIO()
    Image.new("RGB", (100, 90), color).save(buffer, "PNG")
    return buffer.getvalue()


class StubModels:
    """用色块的 RGB 向量构造可复现的命中、并列、库外案例。"""

    def __init__(self):
        self.inputs = []
        self.messages = []

    async def embed(self, *, image=None, text=None):
        assert bool(image) != bool(text)
        self.inputs.append(image or text)
        if image:
            with Image.open(BytesIO(image)) as im:
                assert im.format == "JPEG"
                rgb = im.getpixel((2, 2))
                return [float(x) for x in (*rgb, not any(rgb))]
        # 故意令不同藏品的文字向量相同，以验证藏品过滤。
        return [0.0, 0.0, 0.0, 1.0]

    async def chat(self, messages):
        self.messages.append(messages)
        yield "测试"
        yield "回答"


@pytest.fixture
def models(tmp_path, monkeypatch):
    data, runtime = tmp_path / "data", tmp_path / "runtime"
    (data / "nmc").mkdir(parents=True)
    rows = []
    for key, name, dynasty, colors in [
        ("a", "甲器", "宋", ["red", "#ff0010"]),
        ("b", "乙器", "唐", ["lime"]),
        ("c", "丙器", "商", ["blue"]),
    ]:
        images = []
        url = f"https://example.org/{key}"
        for i, color in enumerate(colors):
            file = f"nmc/{key}-{i}.png"
            (data / file).write_bytes(photo(color))
            images.append({"file": file, "caption": f"角度{i}", "source": url})
        detail = f"nmc/{key}-detail.png"
        (data / detail).write_bytes(photo(colors[0]))
        rows.append({
            "id": key, "name": name, "period": dynasty + "代", "dynasty": dynasty,
            "category": "青铜器" if key == "c" else "陶器",
            "museum": catalog.MUSEUM, "material": "铜" if key == "c" else "陶",
            "form": "罐", "usage": "盛水", "craft": "制胎", "decoration": "素面",
            "aliases": [name+"别称"], "tags": ["容器"],
            "dimensions": "高 5 厘米", "origin": "测试", "warning": "", "summary": name + "概览",
            "images": images,
            "parts": [{"id": key+"-detail", "name": "口沿", "url": url,
                       "text": name+"口沿外撇", "tags": ["外撇"],
                       "image": {"file": detail, "caption": "口沿裁剪", "source": url,
                                 "original": images[0]["file"], "crop": [0, 0, 100, 90]}}],
            "passages": [{"title": name + "来源", "text": name + "资料", "url": url}],
        })
    (data / "catalog.json").write_text(json.dumps(rows), encoding="utf-8")
    (data / "nmc/SHA256SUMS").write_text("\n".join(
        f"{sha256(p.read_bytes()).hexdigest()}  nmc/{p.name}" for p in (data/"nmc").glob("*.png")
    ), "ascii")
    monkeypatch.setattr(main.app, "state", State())
    monkeypatch.setattr(main, "read_catalog", partial(catalog.read_catalog, data, runtime))
    monkeypatch.setattr(main, "Index", partial(index.Index, path=runtime / "qdrant"))
    monkeypatch.setattr(index, "DATA", data)
    monkeypatch.setattr(main, "DATA", data)
    images = next(route.app for route in main.app.routes if getattr(route, "name", None) == "nmc")
    monkeypatch.setattr(images, "directory", data / "nmc")
    monkeypatch.setattr(images, "all_directories", [data / "nmc"])
    models = StubModels()
    monkeypatch.setattr(cloud, "DIMENSION", 4)
    monkeypatch.setattr(cloud, "embed", models.embed)
    monkeypatch.setattr(cloud, "stream_chat", models.chat)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-only")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    monkeypatch.setenv("MATCH_DIRECT", "0.8")
    monkeypatch.setenv("MATCH_GAP", "0.1")
    monkeypatch.setenv("MATCH_FLOOR", "0.6")
    return models


@asynccontextmanager
async def local_app():
    async with main.lifespan(main.app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=main.app), base_url="http://testserver"
    ) as session:
        yield session


@pytest.fixture
async def client(models):
    async with local_app() as session:
        assert await main.app.state.index.build() == 13
        models.inputs.clear()
        yield session


def recognize(client, color):
    return client.post("/api/recognitions", files={"file": ("upload.png", photo(color), "image/png")})


def ask(client, token, key, question="它有多高？"):
    return client.post("/api/chat", json={"id": token, "artifact_id": key, "question": question})


def events(response):
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    result = []
    for packet in response.text.strip().split("\n\n"):
        event, data = packet.splitlines()
        result.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return result


async def test_catalog_works_without_keys_or_vectors(models, monkeypatch):
    monkeypatch.delenv("DASHSCOPE_API_KEY")
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    async with local_app() as client:
        status = (await client.get("/api/status")).json()
        assert status["count"] == 3 and not status["images"] and not status["passages"]
        assert status["configured"] == {"embedding": False, "chat": False}
        result = await client.get("/api/artifacts", params={"q": "器", "dynasty": "宋", "category": "陶器"})
        assert [row["id"] for row in result.json()] == ["a"]
        detail = (await client.get("/api/artifacts/a")).json()
        assert detail["passages"][0]["text"] == "甲器资料"
        assert len(detail["images"]) == 2
        assert (await client.get(detail["cover"])).content == photo("red")
        assert (await client.get("/api/artifacts/unknown")).status_code == 404
        assert (await recognize(client, "red")).json()["status"] == "unmatched"
        assert not models.inputs


async def test_resume_build_and_reopen_without_duplicate_vectors(models, tmp_path):
    async with local_app():
        idx = main.app.state.index
        assert await idx.build(limit=1) == 5
        assert not idx.ready(index.IMAGES)
        assert await idx.build() == 8
        assert len(models.inputs) == 13
    models.inputs.clear()
    async with local_app() as client:
        status = (await client.get("/api/status")).json()
        assert status["images"] and status["passages"]
        assert await main.app.state.index.build() == 0
        assert models.inputs == []
    source = tmp_path / "data" / "catalog.json"
    rows = json.loads(source.read_text(encoding="utf-8"))
    rows[0]["passages"][0]["text"] = "修订过的甲器资料"
    rows[1]["images"][0]["caption"] = "说明文字变更无需再次向量化"
    source.write_text(json.dumps(rows), encoding="utf-8")
    async with local_app():
        idx = main.app.state.index
        assert await idx.build() == 1
        assert len(models.inputs) == 1 and "修订过" in models.inputs[0]
        assert idx.ready(index.IMAGES) and idx.ready(index.TEXTS)


async def test_no_match_is_distinct_from_outage(client, models, monkeypatch):
    response = await recognize(client, "black")
    assert response.status_code == 200
    assert response.json() == {"status": "unmatched", "id": None, "candidates": [], "engine": "qwen", "notice": None}
    assert not main.app.state.visits.items

    async def down(**kwargs):
        raise cloud.CloudError("embedding_network", "向量服务连接中断。")

    monkeypatch.setattr(cloud, "embed", down)
    response = await recognize(client, "red")
    assert response.status_code == 200 and "中断" in response.json()["notice"]
    assert response.json()["engine"] == "local"
    assert not models.messages and not main.app.state.visits.items


async def test_confirm_only_offered_candidates_once(client, models):
    case = (await recognize(client, "yellow")).json()
    token = case["id"]
    assert case["status"] == "confirm"
    assert sorted(row["id"] for row in case["candidates"]) == ["a", "b"]
    url = f"/api/recognitions/{token}/confirm"
    assert (await ask(client, token, "a")).status_code == 409
    assert (await client.post(url, json={"artifact_id": "c"})).status_code == 409
    assert (await client.post(url, json={"artifact_id": "b"})).status_code == 200
    assert (await client.post(url, json={"artifact_id": "a"})).status_code == 409
    assert (await ask(client, token, "a")).status_code == 409
    assert not models.messages
    assert events(await ask(client, token, "b"))[-1][0] == "done"
    assert (await recognize(client, "blue")).json()["status"] == "matched"


async def test_followup_photo_sources_and_visit_isolation(client, models):
    hit = (await recognize(client, "red")).json()
    assert hit["status"] == "matched" and [c["id"] for c in hit["candidates"]] == ["a"]
    token = hit["id"]
    first = events(await ask(client, token, "a", "甲器的纹饰呢？"))
    assert [kind for kind, packet in first] == ["delta", "delta", "done"]
    assert "".join(packet["text"] for kind, packet in first if kind == "delta") == "测试回答"
    assert [s["url"] for s in first[-1][1]["sources"]] == ["https://example.org/a"]
    assert [p["text"] for p in first[-1][1]["passages"]] == ["甲器资料", "甲器口沿外撇"]
    assert events(await ask(client, token, "a"))[-1][0] == "done"
    # 短档案不必为每个问题再做一次文本向量化。
    assert models.inputs and len(models.inputs) == 1 and isinstance(models.inputs[0], bytes)
    second = models.messages[-1]
    assert [m["content"] for m in second[1:-1]] == ["甲器的纹饰呢？", "测试回答"]
    image_part, text_part = second[-1]["content"]
    assert base64.b64decode(image_part["image_url"]["url"].split(",")[1]) == models.inputs[0]
    assert text_part["text"] == "它有多高？"
    other = (await client.post("/api/visits", json={"artifact_id": "b"})).json()["id"]
    assert other != token and (await ask(client, other, "a")).status_code == 409
    assert events(await ask(client, other, "b"))[-1][0] == "done"
    messages = models.messages[-1]
    assert len(messages) == 2 and isinstance(messages[-1]["content"], str)
    assert "乙器资料" in messages[0]["content"] and "甲器" not in messages[0]["content"]
    await client.delete(f"/api/visits/{token}")
    assert (await ask(client, token, "a")).status_code == 410


async def test_section_confirm_and_rejection(client, monkeypatch, models):
    state = main.app.state
    monkeypatch.delenv("DASHSCOPE_API_KEY")
    monkeypatch.setattr(state.local, "recognize", lambda _: ("confirm", ["a"], {"a": "a-detail"}))
    response = (await recognize(client, "red")).json()
    assert response["status"] == "confirm"
    candidate, = response["candidates"]
    assert candidate["museum"] == catalog.MUSEUM
    assert candidate["part"]["id"] == "a-detail"
    token = response["id"]
    assert (await ask(client, token, "a")).status_code == 409
    url = f"/api/recognitions/{token}/confirm"
    assert (await client.post(url, json={"artifact_id": "a", "part_id": "b-detail"})).status_code == 409
    assert (await client.post(url, json={"artifact_id": "a"})).json()["part_id"] == "a-detail"
    assert events(await ask(client, token, "a"))[-1][0] == "done"
    assert "当前关注：口沿" in models.messages[-1][0]["content"]
    await client.delete("/api/visits/" + token)
    assert (await ask(client, token, "a")).status_code == 410


async def test_local_followup_and_detail_scope(client, models, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    invalid = {"artifact_id": "a", "part_id": "b-detail"}
    assert (await client.post("/api/visits", json=invalid)).status_code == 422
    token = (await client.post("/api/visits", json={"artifact_id": "a", "part_id": "a-detail"})).json()["id"]
    packets = events(await ask(client, token, "a", "这处细节有什么特点？"))
    assert "甲器口沿外撇" in packets[0][1]["text"]
    assert packets[-1][1]["sources"][0]["url"] == "https://example.org/a"
    assert "盛水" in events(await ask(client, token, "a", "它的用途呢？"))[0][1]["text"]
    assert "甲器概览" in events(await ask(client, token, "a", "请介绍整件文物"))[0][1]["text"]
    assert "没有提供市场估价" in events(await ask(client, token, "a", "这件文物值多少钱？"))[0][1]["text"]
    assert "甲器口沿外撇" in events(await ask(client, token, "a", "再讲讲这处细节"))[0][1]["text"]
    body = {**invalid, "id": token, "question": "介绍一下"}
    assert (await client.post("/api/chat", json=body)).status_code == 422
    answer = events(await client.post("/api/chat", json={**body, "part_id": None}))
    assert "甲器概览" in answer[0][1]["text"]
    assert not models.inputs and not models.messages


@pytest.mark.parametrize("mode", ["absent", "unready", "timeout", "broken_index", "top3"])
async def test_evidence_is_local_complete_and_scoped(client, models, mode, monkeypatch):
    state = main.app.state
    a = state.records["a"]
    a.passages.extend(catalog.Passage(id=f"a/p/{i}", title="甲器来源", url=f"https://example.org/a/{i}",
                                      text=f"甲器第{i}条资料") for i in (1, 2))
    if mode == "absent":
        state.index = None
        monkeypatch.delenv("DASHSCOPE_API_KEY")
    elif mode == "unready":
        monkeypatch.setattr(state.index, "ready", lambda _: False)
    elif mode == "timeout":
        async def down(**kwargs):
            models.inputs.append(kwargs["text"])
            raise cloud.CloudError("embedding_timeout", "向量请求超时")
        monkeypatch.setattr(cloud, "embed", down)
    elif mode == "broken_index":
        def unavailable(key, vector):
            raise RuntimeError("text collection unavailable")
        monkeypatch.setattr(state.index, "passages", unavailable)
    else:
        monkeypatch.setattr(state.index, "passages", lambda key, vector: a.passages[:3])

    token = (await client.post("/api/visits", json={"artifact_id": a.id})).json()["id"]
    done = events(await ask(client, token, a.id, "它有多重？"))[-1]
    assert done[0] == "done"
    assert bool(models.inputs) == (mode in ("timeout", "broken_index", "top3"))
    assert {s["url"] for s in done[1]["sources"]} == {p.url for p in a.passages}
    evidence = [p["text"] for p in done[1]["passages"]]
    assert len(evidence) == len(a.passages) + len(a.parts)
    assert all(p in models.messages[-1][0]["content"] for p in evidence)
    assert "甲器口沿外撇" in evidence
    assert "乙器" not in models.messages[-1][0]["content"]


@pytest.mark.parametrize("q,expected", [
    ("青铜器商", []), ("商代", ["c"]), (" 商 ", ["c"]), ("口沿 外撇", ["a", "b", "c"]),
    ("甲器别称 盛水", ["a"]), ("容器 唐", ["b"]), ("瓷器", []), ("", ["a", "b", "c"]),
])
async def test_search_within_fields_only(client, q, expected):
    response = await client.get("/api/artifacts", params={"q": q})
    assert [row["id"] for row in response.json()] == expected


async def test_chat_fault_does_not_commit_half_answer_or_block_retry(client, models, monkeypatch):
    token = (await recognize(client, "red")).json()["id"]

    async def interrupted(messages):
        yield "半句话"
        raise cloud.CloudError("chat_network", "讲解中断。")

    with monkeypatch.context() as patch:
        patch.setattr(cloud, "stream_chat", interrupted)
        packets = events(await ask(client, token, "a"))
        assert [kind for kind, data in packets] == ["delta", "error"]
        assert packets[-1][1]["code"] == "chat_network"
    assert events(await ask(client, token, "a"))[-1][0] == "done"
    assert len(models.messages[-1]) == 2


async def test_concurrent_questions_expiry_and_invalid_uploads(client, models, monkeypatch):
    invalid = await client.post("/api/recognitions", files={"file": ("x.jpg", b"not a photo")})
    assert invalid.status_code == 422 and not models.inputs
    blocked = await client.post("/api/visits", headers={"origin": "https://example.org"}, json={"artifact_id": "a"})
    assert blocked.status_code == 403
    token = (await recognize(client, "red")).json()["id"]
    assert (await ask(client, token, "a", "   ")).status_code == 422
    started, resume = asyncio.Event(), asyncio.Event()

    async def slow_chat(messages):
        started.set()
        await asyncio.wait_for(resume.wait(), timeout=5)
        yield "结束"

    monkeypatch.setattr(cloud, "stream_chat", slow_chat)
    task = asyncio.create_task(ask(client, token, "a"))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        assert (await ask(client, token, "a")).status_code == 409
    finally:
        resume.set()
    assert events(await task)[-1][0] == "done"
    main.app.state.visits.items[token].touched -= 1900
    assert (await ask(client, token, "a")).status_code == 410

INDEX_URL = "/api/index/images"
BUILD_HEADERS = {"X-Requested-With": "guide"}


async def test_image_button_is_explicit_images_only_resumable_and_persistent(models, monkeypatch):
    attempts = []
    original = models.embed

    async def unreliable(*, image):
        attempts.append(image)
        if len(attempts) == 3:
            raise cloud.CloudError("embedding_timeout", "请求超时。")
        return await original(image=image)

    monkeypatch.setattr(cloud, "embed", unreliable)
    async with local_app() as session:
        job = main.app.state.image_build
        initial = (await session.get(INDEX_URL)).json()
        assert initial["total"] == initial["pending"] == 7 and initial["status"] == "idle"
        assert (await session.post(INDEX_URL)).status_code == 415
        cross_origin = {**BUILD_HEADERS, "origin": "https://example.org"}
        assert (await session.post(INDEX_URL, headers=cross_origin)).status_code == 403
        with monkeypatch.context() as patch:
            patch.delenv("DASHSCOPE_API_KEY")
            assert (await session.post(INDEX_URL, headers=BUILD_HEADERS)).status_code == 409
        assert not attempts
        assert (await session.post(INDEX_URL, headers=BUILD_HEADERS)).json()["status"] == "running"
        await asyncio.wait_for(job.task, 5)
        failed = (await session.get(INDEX_URL)).json()
        assert failed["status"] == "failed" and failed["completed"] == 2 and failed["pending"] == 5
        assert "超时" in failed["message"]
    async with local_app() as session:
        assert (await session.get(INDEX_URL)).json()["completed"] == 2
        await session.post(INDEX_URL, headers=BUILD_HEADERS)
        await asyncio.wait_for(main.app.state.image_build.task, 5)
        done = (await session.get(INDEX_URL)).json()
        assert done["status"] == "completed" and done["ready"] and done["pending"] == 0
        assert (await session.post(INDEX_URL, headers=BUILD_HEADERS)).json() == done
        state = (await session.get("/api/status")).json()
        assert state["images"] and state["semantic"] and not state["passages"]
        assert len(attempts) == 8 and len(models.inputs) == 7
        assert all(isinstance(x, bytes) for x in models.inputs)
    async with local_app() as session:
        assert (await session.get(INDEX_URL)).json() == done
        assert len(attempts) == 8


async def test_image_button_does_not_duplicate_an_active_task(models, monkeypatch):
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(*, image):
        started.set()
        await release.wait()
        return await models.embed(image=image)

    monkeypatch.setattr(cloud, "embed", slow)
    async with local_app() as session:
        job = main.app.state.image_build
        await session.post(INDEX_URL, headers=BUILD_HEADERS)
        await asyncio.wait_for(started.wait(), 5)
        task = job.task
        assert (await session.post(INDEX_URL, headers=BUILD_HEADERS)).json()["status"] == "running"
        assert job.task is task
        release.set()
        await asyncio.wait_for(task, 5)
        assert len(models.inputs) == 7


async def test_qwen_used_before_local_and_only_with_permission(client, models, monkeypatch):
    calls = []

    def local(_):
        calls.append(1)
        return "matched", ["c"], {"c": "c-detail"}

    monkeypatch.setattr(main.app.state.local, "recognize", local)
    result = (await recognize(client, "red")).json()
    assert result["engine"] == "qwen" and result["candidates"][0]["id"] == "a"
    assert len(models.inputs) == 1
    response = await client.post("/api/recognitions", data={"allow_cloud": "false"},
                                 files={"file": ("photo.png", photo("red"))})
    hit = response.json()
    assert hit["engine"] == "local" and hit["candidates"][0]["part"]["id"] == "c-detail"
    assert calls and len(models.inputs) == 1
