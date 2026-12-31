"""隔离的 API 集成测试。真实 SQLite、Qdrant、图片归一化与 ASGI，两个云端用测试替身。"""

import asyncio
import base64
import json
from contextlib import asynccontextmanager
from functools import partial
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image
from starlette.datastructures import State

from backend import CATALOG_VERSION, MUSEUM, catalog, cloud, index, main
from backend.local import LocalResult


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
        self.comparisons = []
        self.choice = (0, False)

    async def choose(self, photo, references):
        self.comparisons.append((photo, references))
        return self.choice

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
        ("nmc-250872", "鸮尊", "商", ["blue"]),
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
            "category": "青铜器" if key == "nmc-250872" else "陶器",
            "museum": catalog.MUSEUM, "material": "铜" if key == "nmc-250872" else "陶",
            "form": "罐", "usage": "盛水", "craft": "制胎", "decoration": "素面",
            "aliases": ["妇好鸮尊"] if key == "nmc-250872" else [name+"别称"], "tags": ["容器"],
            "dimensions": "口径 7 厘米" if key == "b" else "高 5 厘米", "origin": "测试",
            "warning": "请核对同墓成对器" if key == "nmc-250872" else "", "summary": name + "概览",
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
    monkeypatch.setattr(cloud, "choose_artifact", models.choose)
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
    return client.post("/api/recognitions", data={"allow_cloud": "true"},
                       files={"file": ("upload.png", photo(color), "image/png")})


def ask(client, token, key, question="它有多高？", *, chat_mode="deepseek", **options):
    return client.post("/api/chat", json={"id": token, "artifact_id": key, "question": question,
                                          "chat_mode": chat_mode, "use_photo": True, **options})


ask_local = partial(ask, chat_mode="local")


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
        assert status["museum"] == MUSEUM and status["version"] == CATALOG_VERSION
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


async def test_weak_qwen_retrieval_rechecks_local_without_lowering_match_thresholds(client, models, monkeypatch):
    state = main.app.state
    monkeypatch.setattr(state.local, "recognize", lambda _: LocalResult("matched", ["b"], {"b": "b-detail"}))
    result = (await recognize(client, "black")).json()
    assert result["engine"] == "local" and result["status"] == "matched"
    assert result["candidates"][0]["part"]["id"] == "b-detail"
    assert "本机" in result["notice"] and not models.comparisons

    monkeypatch.setattr(state.local, "recognize", lambda _: LocalResult("matched", ["nmc-250872"], {}))
    rejected = (await recognize(client, "black")).json()
    assert rejected["adjudicated"] and rejected["status"] == "unmatched"
    assert not rejected["candidates"] and len(models.comparisons) == 1


async def test_no_match_is_distinct_from_outage(client, models, monkeypatch):
    response = await recognize(client, "black")
    assert response.status_code == 200
    assert response.json() == {"status": "unmatched", "id": None, "candidates": [], "engine": "local",
                               "notice": "Qwen 未找到可靠候选，已用本机特征复查。", "adjudicated": False}
    assert not main.app.state.visits.items

    async def down(**kwargs):
        raise cloud.CloudError("embedding_network", "向量服务连接中断。")

    monkeypatch.setattr(cloud, "embed", down)
    response = await recognize(client, "red")
    assert response.status_code == 200 and "中断" in response.json()["notice"]
    assert response.json()["engine"] == "local"
    assert not models.messages and not main.app.state.visits.items


async def test_close_candidates_are_ranked_by_vision_but_bound_only_after_confirmation(client, models):
    models.choice = (2, False)
    case = (await recognize(client, "yellow")).json()
    token = case["id"]
    assert case["status"] == "confirm" and case["adjudicated"]
    (query, refs), = models.comparisons
    assert query == models.inputs[0]
    assert {metadata["名称"] for metadata, _, _ in refs} == {"甲器", "乙器"}
    assert all(whole.startswith(b"\xff\xd8") for _, whole, _ in refs)
    winner, other = case["candidates"]
    assert winner["name"] == refs[1][0]["名称"] and winner["part"] is None
    assert other["name"] == refs[0][0]["名称"]
    assert (await ask(client, token, winner["id"])).status_code == 409
    url = f"/api/recognitions/{token}/confirm"
    assert (await client.post(url, json={"artifact_id": winner["id"]})).status_code == 200
    assert (await client.post(url, json={"artifact_id": other["id"]})).status_code == 409
    assert (await ask(client, token, other["id"])).status_code == 409
    assert not models.messages
    assert events(await ask(client, token, winner["id"]))[-1][0] == "done"


@pytest.mark.parametrize("use_detail", [True, False])
async def test_weak_single_vector_still_requires_confirmation(client, models, monkeypatch, use_detail):
    for key in ("MATCH_DIRECT", "MATCH_GAP", "MATCH_FLOOR"):
        monkeypatch.delenv(key, raising=False)
    models.choice = (1, use_detail)
    monkeypatch.setattr(main.app.state.index, "rank_images",
                        lambda _: ([("a", .80), ("b", .76)], {"a": "a-detail"}))
    case = (await recognize(client, "red")).raise_for_status().json()
    assert case["status"] == "confirm" and case["adjudicated"]
    winner, = case["candidates"]
    assert winner["id"] == "a"
    assert (winner["part"] or {}).get("id") == ("a-detail" if use_detail else None)
    assert (await ask_local(client, case["id"], "a")).status_code == 409
    choice = {"artifact_id": "a", "part_id": "a-detail"}
    response = await client.post(f"/api/recognitions/{case['id']}/confirm", json=choice)
    assert response.status_code == (200 if use_detail else 409)


async def test_followup_photo_sources_and_visit_isolation(client, models):
    hit = (await recognize(client, "red")).json()
    assert hit["status"] == "matched" and [c["id"] for c in hit["candidates"]] == ["a"]
    assert not hit["adjudicated"] and not models.comparisons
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


async def test_ambiguous_single_candidate_can_be_rejected_without_creating_a_visit(client, models):
    response = (await recognize(client, "blue")).json()
    assert response["status"] == "unmatched" and response["adjudicated"]
    assert "补拍" in response["notice"] and response["candidates"] == [] and response["id"] is None
    assert "成对" in models.comparisons[0][1][0][0]["辨别提示"]
    assert not models.messages and not main.app.state.visits.items


@pytest.mark.parametrize("source", ["qwen", "sift", "semantic"])
async def test_visual_vote_cannot_auto_open_protected_or_semantic_only_hits(client, models, monkeypatch, source):
    state = main.app.state
    models.choice = (1, False)
    key = "a" if source == "semantic" else "nmc-250872"
    if source != "qwen":
        monkeypatch.setattr(state.index, "ready", lambda _: False)
    if source == "sift":
        monkeypatch.setattr(state.local, "_duplicate", lambda _: (key, key + "-detail"))
    if source == "semantic":
        # Real local fallback on textured pixels, with just the optional model stubbed.
        def suggest(photo, *, retry_center):
            return "confirm", ["a", "b"], {"a": "a-detail", "b": None}

        monkeypatch.setattr(state.local, "semantic", SimpleNamespace(suggest=suggest))
        picture = Image.new("RGB", (100, 90), "black")
        picture.paste("white", (0, 0, 50, 90))
        buf = BytesIO()
        picture.save(buf, "PNG")
        result = await client.post("/api/recognitions", data={"allow_cloud": "true"},
                                   files={"file": ("scan.png", buf.getvalue())})
    else:
        result = await recognize(client, "blue")
    body = result.raise_for_status().json()
    assert body["adjudicated"] and body["status"] == "confirm"
    expected = [key, "b"] if source == "semantic" else [key]
    assert [c["id"] for c in body["candidates"]] == expected
    assert body["candidates"][0]["part"] is None
    assert "展签" in body["notice"]
    token = body["id"]
    assert (await ask_local(client, token, key)).status_code == 409
    url = f"/api/recognitions/{token}/confirm"
    unknown = "nmc-250872" if source == "semantic" else "b"
    assert (await client.post(url, json={"artifact_id": unknown})).status_code == 409
    assert (await client.post(url, json={"artifact_id": key})).status_code == 200


async def test_local_shortlist_can_be_resolved_by_vision_with_part_focus(client, monkeypatch, models):
    state = main.app.state
    monkeypatch.setattr(state.index, "ready", lambda _: False)
    models.choice = (1, True)
    monkeypatch.setattr(state.local, "recognize", lambda _: LocalResult("confirm", ["a"], {"a": "a-detail"}))
    response = (await recognize(client, "red")).json()
    assert response["status"] == "matched" and response["adjudicated"] and not models.inputs
    metadata, whole, detail = models.comparisons[0][1][0]
    assert metadata["局部"] == "口沿" and whole and detail
    candidate, = response["candidates"]
    assert candidate["museum"] == catalog.MUSEUM
    assert candidate["part"]["id"] == "a-detail"
    token = response["id"]
    assert events(await ask(client, token, "a"))[-1][0] == "done"
    assert "当前关注：口沿" in models.messages[-1][0]["content"]
    await client.delete("/api/visits/" + token)
    assert (await ask(client, token, "a")).status_code == 410


@pytest.mark.parametrize("mode", ["no_key", "offline", "timeout"])
async def test_unavailable_review_keeps_candidates_until_explicit_choice(client, monkeypatch, models, mode):
    state = main.app.state
    monkeypatch.setattr(state.local, "recognize", lambda _: LocalResult("confirm", ["a", "b"], {"a": "a-detail"}))
    if mode == "no_key":
        monkeypatch.delenv("DASHSCOPE_API_KEY")
    elif mode == "timeout":
        async def timeout(*args):
            raise cloud.CloudError("vision_timeout", "比对超时。")
        monkeypatch.setattr(cloud, "choose_artifact", timeout)
    result = await client.post("/api/recognitions", data={"allow_cloud": str(mode != "offline")},
                               files={"file": ("upload.png", photo("yellow"))})
    value = result.json()
    assert value["status"] == "confirm" and value["id"]
    assert [c["id"] for c in value["candidates"]] == ["a", "b"]
    if mode == "timeout":
        assert "超时" in value["notice"]
    else:
        assert value["candidates"][0]["part"]["id"] == "a-detail"
    assert value["adjudicated"] == (mode == "timeout")
    if mode != "timeout":
        assert not models.inputs and not models.comparisons
    token = value["id"]
    assert (await ask_local(client, token, "a")).status_code == 409
    confirm = partial(client.post, f"/api/recognitions/{token}/confirm")
    assert (await confirm(json={"artifact_id":"nmc-250872"})).status_code == 409
    assert (await confirm(json={"artifact_id":"b", "part_id":"a-detail"})).status_code == 409
    assert (await confirm(json={"artifact_id":"b", "part_id":"b-detail"})).status_code == 409
    choice = {"artifact_id":"a", "part_id":None if mode == "timeout" else "a-detail"}
    first = await confirm(json=choice)
    assert first.status_code == 200 and first.json() == {"id":token, **choice}
    assert (await confirm(json=choice)).json() == first.json()
    assert (await confirm(json={"artifact_id":"b"})).status_code == 409
    assert (await ask_local(client, token, "b")).status_code == 409
    reply = events(await ask_local(client, token, "a", "介绍一下"))[0][1]["text"]
    assert ("甲器概览" if mode == "timeout" else "甲器口沿外撇") in reply
    await client.delete("/api/visits/"+token)
    assert (await confirm(json=choice)).status_code == 410


async def test_local_followup_and_detail_scope(client, models, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    invalid = {"artifact_id": "a", "part_id": "b-detail"}
    assert (await client.post("/api/visits", json=invalid)).status_code == 422
    token = (await client.post("/api/visits", json={"artifact_id": "a", "part_id": "a-detail"})).json()["id"]
    packets = events(await ask_local(client, token, "a", "这处细节有什么特点？"))
    assert "甲器口沿外撇" in packets[0][1]["text"]
    assert packets[-1][1]["sources"][0]["url"] == "https://example.org/a"
    assert "盛水" in events(await ask_local(client, token, "a", "它的用途呢？"))[0][1]["text"]
    assert "甲器概览" in events(await ask_local(client, token, "a", "请介绍整件文物"))[0][1]["text"]
    assert "没有提供市场估价" in events(await ask_local(client, token, "a", "这件文物值多少钱？"))[0][1]["text"]
    assert "甲器口沿外撇" in events(await ask_local(client, token, "a", "再讲讲这处细节"))[0][1]["text"]
    body = {**invalid, "id": token, "question": "介绍一下"}
    assert (await client.post("/api/chat", json=body)).status_code == 422
    answer = events(await client.post("/api/chat", json={**body, "part_id": None}))
    assert "甲器概览" in answer[0][1]["text"]
    assert not models.inputs and not models.messages


async def test_local_photo_chat_stays_local_when_another_tab_enables_models(client, models, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    token = (await recognize(client, "red")).json()["id"]
    models.inputs.clear()
    assert "甲器概览" in events(await ask_local(client, token, "a", "介绍一下"))[0][1]["text"]
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only")
    assert "盛水" in events(await ask_local(client, token, "a", "用途呢？"))[0][1]["text"]
    assert (await ask(client, token, "a")).status_code == 409
    region = {"image_id": "visitor", "x": 0, "y": 0, "w": .5, "h": .5}
    assert (await ask_local(client, token, "a", region=region)).status_code == 503
    # Older pages omit the mode altogether, even on their first request.
    other = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    body = {"id": other, "artifact_id": "a", "question": "它的用途呢？"}
    assert "盛水" in events(await client.post("/api/chat", json=body))[0][1]["text"]
    assert not models.messages and not models.inputs


@pytest.mark.parametrize("mode", ["deepseek_only", "absent", "unready", "timeout", "broken_index", "top3"])
async def test_long_archive_search_is_scoped_and_falls_back_locally(client, models, mode, monkeypatch):
    state = main.app.state
    a = state.records["a"]
    a.dimensions = "通高101.9厘米"
    a.passages = [catalog.Passage(id=f"a/p/{i}", artifact_id="a", position=i,
                                  title=f"摘录{i}", text=text, url=f"https://example.org/a/{i // 3}")
                  for i, text in enumerate(("通高101.9厘米", "第一段", "第二段", "高102厘米",
                                            "甲", "乙", "丙", "丁", "戊", "己"))]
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
        monkeypatch.setattr(state.index, "passages",
                            lambda key, vector: [a.passages[0], state.records["b"].passages[0], a.passages[3]])

    token = (await client.post("/api/visits", json={"artifact_id": a.id})).json()["id"]
    chat_mode = "deepseek" if mode == "deepseek_only" else "deepseek_with_search"
    done = events(await ask(client, token, a.id, "请补充一句", chat_mode=chat_mode))[-1]
    assert done[0] == "done"
    assert bool(models.inputs) == (mode in ("timeout", "broken_index", "top3"))
    expected = [a.passages[0], a.passages[3]] if mode == "top3" else [*a.passages, *a.parts]
    assert {s["url"] for s in done[1]["sources"]} == {p.url for p in expected}
    evidence = [p["text"] for p in done[1]["passages"]]
    assert evidence == [p.text for p in expected]
    assert all(p in models.messages[-1][0]["content"] for p in evidence)
    assert "101.9" in "".join(evidence) and "102" in "".join(evidence)
    assert ("甲器口沿外撇" in evidence) == (mode != "top3")
    assert "乙器" not in models.messages[-1][0]["content"]


@pytest.mark.parametrize("q,expected", [
    ("青铜器商", []), ("商代", ["nmc-250872"]), (" 商 ", ["nmc-250872"]), ("口沿 外撇", ["a", "b", "nmc-250872"]),
    ("妇好鸮尊", ["nmc-250872"]), ("鸮", ["nmc-250872"]), ("尊商", []),
    ("甲器别称 盛水", ["a"]), ("容器 唐", ["b"]), ("瓷器", []), ("", ["a", "b", "nmc-250872"]),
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
        return LocalResult("matched", ["b"], {"b": "b-detail"})

    monkeypatch.setattr(main.app.state.local, "recognize", local)
    result = (await recognize(client, "red")).json()
    assert result["engine"] == "qwen" and result["candidates"][0]["id"] == "a"
    assert len(models.inputs) == 1
    response = await client.post("/api/recognitions", data={"allow_cloud": "false"},
                                 files={"file": ("photo.png", photo("red"))})
    hit = response.json()
    assert hit["engine"] == "local" and hit["candidates"][0]["part"]["id"] == "b-detail"
    assert calls and len(models.inputs) == 1


def images_sent(messages):
    return [Image.open(BytesIO(base64.b64decode(part["image_url"]["url"].split(",")[1])))
            for part in messages[-1]["content"] if part["type"] == "image_url"]


async def test_visitors_region_is_oriented_and_rewrites_use_the_original_snapshot(client, models):
    # 顺时针旋转后，原图左红右绿应为上红下绿。
    raw = Image.new("RGB", (100, 90), "red")
    raw.paste((0, 255, 0), (50, 0, 100, 90))
    exif = Image.Exif()
    exif[274] = 6
    data = BytesIO()
    raw.save(data, "JPEG", exif=exif)
    hit = (await client.post("/api/recognitions", data={"allow_cloud": "true"},
                             files={"file": ("rotated.jpg", data.getvalue())})).json()
    assert hit["status"] == "matched" and hit["candidates"][0]["id"] == "a"
    token = hit["id"]
    region = {"image_id": "visitor", "x": 0, "y": .5, "w": 1, "h": .5}
    first = events(await ask(client, token, "a", "这是什么？", style="儿童", region=region))[-1]
    assert first[0] == "done"
    original = models.messages[-1]
    assert "儿童" in original[0]["content"] and "访客照片" in original[0]["content"]
    full, detail = images_sent(original)
    assert full.size == (90, 100) and detail.size == (90, 50) and not full.getexif()
    assert full.getpixel((30, 20))[0] > 230 and detail.getpixel((30, 20))[1] > 230
    assert events(await ask(client, token, "a", "后来呢？"))[-1][0] == "done"
    assert len(images_sent(models.messages[-1])) == 1
    turn_id = first[1]["turn_id"]
    rewrite = events(await ask(client, token, "a", "这是什么？", style="专业", rewrite_of=turn_id))[-1]
    assert rewrite == first
    revised = models.messages[-1]
    assert len(revised) == 2 and "专业" in revised[0]["content"]
    assert "测试回答" in revised[-1]["content"][-1]["text"]
    assert revised[-1]["content"][:2] == original[-1]["content"][:2]
    visit = main.app.state.visits.items[token]
    assert len(visit.history) == 4 and len(visit.turns) == 2
    assert (await ask(client, token, "a", "新问题", rewrite_of=turn_id)).status_code == 409
    assert (await ask(client, token, "a", "这是什么？", rewrite_of=turn_id,
                      region={**region, "y": 0})).status_code == 409
    other = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    assert (await ask(client, other, "a", "这是什么？", rewrite_of=turn_id)).status_code == 409
    visit.touched -= 1900
    assert (await ask(client, token, "a", "这是什么？", region=region)).status_code == 410
    assert len(models.messages) == 3


@pytest.mark.parametrize("x,side,opposite", [(.62, "右", "左"), (.04, "左", "右")])
async def test_selected_side_uses_the_center_of_the_oriented_photo(client, models, monkeypatch, x, side, opposite):
    token = (await recognize(client, "red")).json()["id"]
    region = {"image_id": "visitor", "x": x, "y": .44, "w": .34, "h": .18}
    result = events(await ask(client, token, "a", "为什么？", region=region))
    assert result[-1][0] == "done"
    assert f"选框中心位于画面{side}侧，纵向居中" in models.messages[-1][0]["content"]
    first = result[-1][1]["turn_id"]

    async def mistaken_rewrite(messages):
        assert f"画面{side}侧" in messages[0]["content"]
        yield "您圈出的选区位于"
        yield f"画面{opposite}侧。"

    monkeypatch.setattr(cloud, "stream_chat", mistaken_rewrite)
    retry = events(await ask(client, token, "a", "为什么？", style="专业", rewrite_of=first))
    assert [event for event, _ in retry] == ["error"]
    assert retry[0][1]["code"] == "chat_region"
    assert main.app.state.visits.items[token].turns[first].answer == "测试回答"


async def test_only_current_references_inside_picture_are_accepted(client, models):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    item = (await client.get("/api/artifacts/a")).json()
    region = {"image_id": item["images"][1]["id"], "x": .2, "y": .1, "w": .4, "h": .5}
    for invalid in ({"image_id": "b/i/0"}, {"h": 0}, {"w": .00001}, {"x": -.1}, {"x": .8}, {"y": "0.2"}):
        assert (await ask(client, token, "a", region={**region, **invalid})).status_code == 422
    assert (await ask(client, token, "a", region={**region, "image_id": "visitor"})).status_code == 409
    assert (await ask(client, token, "a", style="未知模式")).status_code == 422
    assert not models.messages
    assert events(await ask(client, token, "a", region=region))[-1][0] == "done"
    assert "馆藏参考图" in models.messages[-1][0]["content"]
    full, detail = images_sent(models.messages[-1])
    assert full.size == (100, 90) and detail.size == (40, 45)
    assert events(await ask(client, token, "a"))[-1][0] == "done"
    assert isinstance(models.messages[-1][-1]["content"], str)


async def test_two_image_fallback_never_replays_a_partial_answer(client, models, monkeypatch):
    token = (await recognize(client, "red")).json()["id"]
    region = {"image_id": "visitor", "x": 0, "y": 0, "w": .5, "h": .5}
    interrupted = False

    async def provider(messages):
        models.messages.append(messages)
        if len(images_sent(messages)) == 2:
            if interrupted:
                yield "半句话"
            raise cloud.CloudError("chat_input", "只支持一张图")
        yield "左边是全图"

    monkeypatch.setattr(cloud, "stream_chat", provider)
    assert events(await ask(client, token, "a", region=region))[-1][0] == "done"
    assert len(models.messages) == 2 and "合并图" in models.messages[1][0]["content"]
    panel, = images_sent(models.messages[1])
    assert panel.size == (1608, 800)
    interrupted = True
    assert events(await ask(client, token, "a", region=region))[-1][0] == "error"
    assert len(models.messages) == 3 and len(main.app.state.visits.items[token].turns) == 1


@pytest.mark.parametrize("question,answer", [
    ("讲讲它的来历", "甲器 dates to the Song dynasty."),
    ("它有多高？", "甲器 (甲器别称) — Body height (器身高): 5 cm."),
    ("上口最大径是多少？", "甲器 — Maximum rim diameter [上口最大径]: 44.4 cm."),
    ("上口最大径是多少？", "甲器 — 上口最大径 (maximum rim diameter): 44.4 cm."),
    ("它有多高？", "The Four-Handled Pottery Jar (甲器) stands 5 cm tall."),
    ("它有多高？", "甲器 — Height: 5 cm. Source: 中国国家博物馆。"),
])
async def test_english_guide_answers_a_chinese_question_in_one_call(client, models, monkeypatch, question, answer):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]

    async def provider(messages):
        models.messages.append(messages)
        yield answer

    monkeypatch.setattr(cloud, "stream_chat", provider)
    result = events(await ask(client, token, "a", question, style="英文"))
    assert [kind for kind, _ in result] == ["delta", "done"]
    assert result[0][1]["text"] == answer
    request, = models.messages
    assert "甲器资料" in request[0]["content"]
    prompt = request[-1]["content"]
    assert question in prompt and "English" in prompt.split(question)[-1]
    visit = main.app.state.visits.items[token]
    assert visit.history == [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


@pytest.mark.parametrize("draft,english", [
    ("甲器是宋代的陶罐。", "This is a pottery jar from the Song dynasty."),
    ("甲器的高度是 5 cm，属于宋代陶器。", "This Song dynasty pottery jar is 5 cm tall."),
    ("甲器（Pottery Jar）来自宋代。", "This pottery jar dates to the Song dynasty."),
    ("甲器（Four-Handled Pottery Jar）属宋代。", "This jar dates to the Song dynasty."),
    ("Four-Handled Pottery Jar（甲器）属宋代。", "This jar dates to the Song dynasty."),
    ("甲器属 Song dynasty。", "It dates to the Song dynasty."),
    ("甲器别称 (four-handled pottery jar) 高 5 cm。", "This jar is 5 cm tall."),
    ("甲器高 5 cm（50 mm）。", "The height is 5 cm (50 mm)."),
    ("甲器属于 Song dynasty。", "It dates to the Song dynasty."),
])
async def test_english_guide_corrects_only_the_draft_before_publishing(client, models, monkeypatch, draft, english):
    token = (await recognize(client, "red")).json()["id"]
    assert events(await ask(client, token, "a", "上一轮问题"))[-1][0] == "done"
    models.messages.clear()
    region = {"image_id": "visitor", "x": .1, "y": .2, "w": .2, "h": .3}

    async def provider(messages):
        models.messages.append(messages)
        if len(models.messages) == 1:
            yield draft[:3]
            yield draft[3:]
        else:
            yield english

    monkeypatch.setattr(cloud, "stream_chat", provider)
    result = events(await ask(client, token, "a", "讲讲它的来历", style="英文", region=region))
    assert [kind for kind, _ in result] == ["delta", "done"]
    assert result[0][1]["text"] == "甲器\n" + english
    first, correction = models.messages
    assert len(images_sent(first)) == 2 and "上一轮问题" in first[1]["content"]
    assert "English" in first[-1]["content"][-1]["text"]
    assert len(correction) == 2 and "English" in correction[0]["content"]
    assert correction[1] == {"role": "user", "content": draft}
    visit = main.app.state.visits.items[token]
    assert len(visit.turns) == 2 and len(visit.history) == 4
    assert visit.history[-1]["content"] == result[0][1]["text"]
    assert result[-1][1]["passages"][0]["text"] == "甲器资料"


async def test_english_translation_with_only_an_english_name_is_not_published(client, models, monkeypatch):
    main.app.state.records["a"].name = "四羊青铜方尊"
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]

    async def provider(messages):
        models.messages.append(messages)
        yield "四羊青铜方尊属商代。" if len(models.messages) == 1 else "四羊青铜方尊（Four-Ram Square Zun）属商代。"

    monkeypatch.setattr(cloud, "stream_chat", provider)
    result = events(await ask(client, token, "a", "它是什么朝代的？", style="英文"))
    assert [kind for kind, _ in result] == ["error"] and result[0][1]["code"] == "chat_language"
    assert len(models.messages) == 2
    visit = main.app.state.visits.items[token]
    assert not visit.turns and not visit.history


@pytest.mark.parametrize("draft,translation", [
    ("选框位于画面右侧。", "The selection is on the right."),
    ("选框位于画面左侧。", "The selected area is on the right."),
])
async def test_english_translation_checks_region_before_and_after(client, models, monkeypatch, draft, translation):
    token = (await recognize(client, "red")).json()["id"]
    region = {"image_id": "visitor", "x": .1, "y": .2, "w": .2, "h": .3}

    async def provider(messages):
        models.messages.append(messages)
        yield draft if len(models.messages) == 1 else translation

    monkeypatch.setattr(cloud, "stream_chat", provider)
    result = events(await ask(client, token, "a", "这里是什么？", style="英文", region=region))
    assert [kind for kind, _ in result] == ["error"] and result[0][1]["code"] == "chat_region"
    assert len(models.messages) == (1 if "右侧" in draft else 2)
    assert not main.app.state.visits.items[token].history


async def test_english_guide_does_not_translate_interrupted_streams(client, models, monkeypatch):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]

    async def interrupted(messages):
        models.messages.append(messages)
        yield "收到一半"
        raise cloud.CloudError("chat_network", "连接中断")

    monkeypatch.setattr(cloud, "stream_chat", interrupted)
    result = events(await ask(client, token, "a", style="英文"))
    assert [kind for kind, _ in result] == ["error"] and result[0][1]["code"] == "chat_network"
    assert len(models.messages) == 1 and not main.app.state.visits.items[token].history


async def test_short_english_and_failed_rewrite_preserve_original(client, models, monkeypatch):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    first = events(await ask(client, token, "a"))[-1][1]
    visit = main.app.state.visits.items[token]
    turn_id = first["turn_id"]
    snapshot = visit.turns[turn_id]
    response = "高约 5 厘米。" + "示例细节" * 25

    async def provider(messages):
        models.messages.append(messages)
        yield response

    monkeypatch.setattr(cloud, "stream_chat", provider)
    short = events(await ask(client, token, "a", style="快速浏览", rewrite_of=turn_id))
    assert short[0][1]["text"] == "高约 5 厘米。" and short[-1][1] == first
    response = "The height is 5 cm."
    english = events(await ask(client, token, "a", style="英文", rewrite_of=turn_id))
    assert "甲器" in english[0][1]["text"] and response in english[0][1]["text"]
    models.messages.clear()
    response = "中文"
    failed = events(await ask(client, token, "a", style="英文", rewrite_of=turn_id))
    assert [event for event, _ in failed] == ["error"]
    assert failed[0][1]["code"] == "chat_language" and len(models.messages) == 2
    assert visit.turns == {turn_id: snapshot} and len(visit.history) == 2


async def test_comparison_is_ordered_scoped_and_independent(client, models):
    async def compare(*ids):
        return await client.post("/api/comparisons", json={"artifact_ids": ids})

    for invalid in (("a",), ("b", "b"), ("a", "b", "nmc-250872", "a")):
        assert (await compare(*invalid)).status_code == 422
    assert (await compare("a", "unknown")).status_code == 404
    token = (await compare("a", "b")).json()["id"]
    assert (await ask(client, token, "b")).status_code == 409
    region = {"image_id": "a/i/0", "x": 0, "y": 0, "w": .5, "h": .5}
    assert (await ask(client, token, "a", region=region)).status_code == 422
    done = events(await ask(client, token, "a", "哪件更高？", style="历史爱好者"))[-1]
    assert done[0] == "done"
    assert [s["artifact_id"] for s in done[1]["sources"]] == ["a", "b"]
    assert [s["artifact_name"] for s in done[1]["passages"]] == ["甲器", "乙器"]
    text = models.messages[-1][0]["content"]
    assert all(v in text for v in ("历史爱好者", "口径 7 厘米", "高 5 厘米", "不可混比"))
    assert "鸮尊" not in text
    assert events(await ask(client, token, "a", "它们的年代呢？"))[-1][0] == "done"
    assert models.messages[-1][1]["content"] == "哪件更高？"
    new = (await compare("b", "nmc-250872")).json()["id"]
    assert events(await ask(client, new, "b"))[-1][0] == "done"
    assert len(models.messages[-1]) == 2 and "甲器" not in models.messages[-1][0]["content"]


async def test_souvenir_accepts_only_an_observation_with_scoped_labels(client, models, monkeypatch):
    payload = {"artifact_ids": ["a", "a", "b"]}
    response = "【1】与【2】的轮廓令人难忘。"

    async def provider(messages):
        models.messages.append(messages)
        yield response

    monkeypatch.setattr(cloud, "stream_chat", provider)
    assert (await client.post("/api/souvenir", json=payload)).json() == {"text": "甲器与乙器的轮廓令人难忘。"}
    assert models.messages[-1][-1]["content"] == "【1】 甲器概览\n【2】 乙器概览"
    for response in ("【1】和【3】", "【1】共计 4 次", "【1】与妇好鸮尊", "两件藏品"):
        assert (await client.post("/api/souvenir", json=payload)).status_code == 502
    assert (await client.post("/api/souvenir", json={"artifact_ids": ["missing"]})).status_code == 404
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    assert (await client.post("/api/souvenir", json=payload)).status_code == 503


async def test_only_manifest_examples_and_selected_catalog_images_are_served(client):
    data = main.DATA
    (data / "nmc/hidden.png").write_bytes(photo("white"))
    assert (await client.get("/nmc/hidden.png")).status_code == 404
    samples = data / "nmc/eval"
    samples.mkdir()
    historical = data / "eval"
    historical.mkdir()
    (historical / "older.png").write_bytes(photo("red"))
    (samples / "new.png").write_bytes(photo("blue"))
    (samples / "private.png").write_bytes(photo("yellow"))
    rows = [{"file": file, "url": "https://example.org", "credit": "test", "license": "CC0",
             "description": file, "example": show}
            for file, show in [("older.png", True), ("new.png", True), ("private.png", False), ("../x.jpg", True)]]
    (samples / "cases.json").write_text(json.dumps(rows))
    examples = (await client.get("/api/examples")).json()
    assert [item["description"] for item in examples[4:]] == ["older.png", "new.png"]
    assert (await client.get(examples[4]["path"])).content == photo("red")
    assert (await client.get(examples[5]["path"])).content == photo("blue")
    assert (await client.get("/nmc/eval/new.png")).status_code == 404
    assert (await client.get("/api/examples/private.png")).status_code == 404


async def test_tour_intent_accepts_only_known_themes_and_stops(client, monkeypatch):
    question = {"request": "六分钟，先看鸮尊，想看青铜器"}
    result = {"theme": "青铜器", "first": "nmc-250872", "minutes": 6}

    async def provider(messages):
        assert "nmc-250872" in messages[0]["content"] and messages[1]["content"] == question["request"]
        yield json.dumps(result)

    monkeypatch.setattr(cloud, "stream_chat", provider)
    assert (await client.post("/api/tour-intent", json=question)).json() == result
    result["first"] = "unknown"
    assert (await client.post("/api/tour-intent", json=question)).json() == {}
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    assert (await client.post("/api/tour-intent", json=question)).status_code == 503


async def test_tour_intent_rejects_an_invented_first_stop_and_malformed_json(client, monkeypatch):
    reply = json.dumps({"theme": "青铜器", "first": "nmc-250872", "minutes": 6})

    async def provider(messages):
        yield reply

    monkeypatch.setattr(cloud, "stream_chat", provider)
    for text in ("下一站去了解鸮尊", "先去参观鸮尊"):
        parsed = (await client.post("/api/tour-intent", json={"request": text})).json()
        assert parsed["first"] == "nmc-250872"
    for text in ("我已经看过鸮尊了", "优先看鸮尊", "我看过鸮尊，下一站看甲器", "从鸮尊离开后看什么？",
                 "不要先看鸮尊", "别再先看鸮尊", "下一站看鸮尊，改成先看甲器"):
        parsed = (await client.post("/api/tour-intent", json={"request": text})).json()
        assert parsed["first"] is None and parsed["theme"] == "青铜器"
    reply = "not JSON"
    assert (await client.post("/api/tour-intent", json={"request": "推荐有故事的文物"})).status_code == 503


async def test_measurement_disagreements_survive_comparison_and_short_rewrite(client, models, monkeypatch):
    records = main.app.state.records
    for key, name, values in (("a", "四羊青铜方尊", ["高58.6厘米", "器身高58.3厘米"]),
                              ("b", "大盂鼎", ["通高101.9厘米", "高102厘米"])):
        item = records[key]
        item.name = name
        item.passages = [catalog.Passage(id=f"{key}/p/{i}", artifact_id=key, position=i, title=f"{name}资料{i}",
                                          text=value, url=f"https://example.org/{key}/{i}")
                         for i, value in enumerate(values)]
        item.dimensions = "、".join(values)
    token = (await client.post("/api/comparisons", json={"artifact_ids": ["a", "b"]})).json()["id"]
    answer = events(await ask(client, token, "a", "谁更高？"))[-1][1]
    assert len(answer["sources"]) == 4
    assert [p["text"] for p in answer["passages"]] == ["高58.6厘米", "器身高58.3厘米", "通高101.9厘米", "高102厘米"]
    prompt = models.messages[-1][0]["content"]
    assert "不算精确差值" in prompt and all(p["text"] in prompt for p in answer["passages"])

    async def verbose(messages):
        yield "国博专题记大盂鼎通高101.9厘米。" + "另外" * 52 + "导览记高102厘米。"

    monkeypatch.setattr(cloud, "stream_chat", verbose)
    failed = events(await ask(client, token, "a", "谁更高？", style="快速浏览", rewrite_of=answer["turn_id"]))
    assert failed[0][0] == "error" and failed[0][1]["code"] == "chat_length"


async def test_region_and_rewrite_use_original_part_without_overwriting_current_focus(client, models):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    region = {"image_id": "a-detail", "x": 0, "y": 0, "w": .5, "h": .5}
    first = events(await ask(client, token, "a", region=region, part_id="a-detail"))[-1]
    assert first[0] == "done"
    assert "当前关注：口沿" in models.messages[-1][0]["content"]
    assert images_sent(models.messages[-1])[-1].size == (50, 45)
    assert (await ask(client, token, "a", region={**region, "image_id": "b-detail"})).status_code == 422
    assert events(await ask(client, token, "a", part_id=None))[-1][0] == "done"
    assert "当前关注：口沿" not in models.messages[-1][0]["content"]
    revised = events(await ask(client, token, "a", style="儿童", rewrite_of=first[1]["turn_id"]))[-1]
    assert revised == first
    assert "当前关注：口沿" in models.messages[-1][0]["content"]
    assert main.app.state.visits.items[token].parts["a"] is None


async def test_offline_chat_rejects_unsupported_image_and_comparison_questions(client, monkeypatch, models):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    pair = (await client.post("/api/comparisons", json={"artifact_ids": ["a", "b"]})).json()["id"]
    assert (await ask_local(client, pair, "a")).status_code == 503
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    region = {"image_id": "a-detail", "x": 0, "y": 0, "w": .5, "h": .5}
    assert (await ask_local(client, token, "a", region=region)).status_code == 503
    assert (await ask(client, token, "a")).status_code == 503
    assert events(await ask_local(client, token, "a"))[-1][0] == "done"
    assert not models.inputs and not models.messages


async def test_photo_requires_independent_consent_for_matching_and_chat(client, models, monkeypatch):
    monkeypatch.setattr(main.app.state.local, "recognize", lambda _: LocalResult("matched", ["a"], {}))
    hit = (await client.post("/api/recognitions", files={"file": ("x.png", photo("red"))})).json()
    assert hit["engine"] == "local" and not models.inputs and not models.comparisons
    body = {"id": hit["id"], "artifact_id": "a", "question": "用途？", "chat_mode": "deepseek"}
    first = events(await client.post("/api/chat", json=body))[-1][1]
    assert isinstance(models.messages[-1][-1]["content"], str)
    region = {"image_id": "visitor", "x": 0, "y": 0, "w": .5, "h": .5}
    assert (await client.post("/api/chat", json={**body, "region": region})).status_code == 409
    assert len(models.messages) == 1
    await client.post("/api/chat", json={**body, "rewrite_of": first["turn_id"], "use_photo": True})
    assert isinstance(models.messages[-1][-1]["content"], str)
    last = events(await client.post("/api/chat", json={**body, "use_photo": True}))[-1][1]
    assert len(images_sent(models.messages[-1])) == 1
    assert (await client.post("/api/chat", json={**body, "rewrite_of": last["turn_id"]})).status_code == 409
    assert len(models.messages) == 3


async def test_expired_chat_cannot_publish_an_immediately_ready_answer(client, models, monkeypatch):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    with monkeypatch.context() as patch:
        patch.setattr(main, "CHAT_SECONDS", 0)
        result = events(await ask(client, token, "a", "已过期"))
    assert [kind for kind, _ in result] == ["error"]
    assert result[0][1]["code"] == "chat_timeout" and not models.messages
    assert events(await ask(client, token, "a", "下一题"))[-1][0] == "done"
    assert len(models.messages[-1]) == 2


@pytest.mark.parametrize("event", ["delta", "done", "error"])
async def test_deadline_during_send_cannot_finish_late_or_duplicate_a_terminal_event(event, monkeypatch):
    async def ready():
        yield main.packet(event)
        if event == "delta":
            yield main.packet("done")

    loop = asyncio.get_running_loop()
    deadline = loop.time() + 60
    stream = main._timed_guide(ready(), deadline)
    assert await anext(stream) == main.packet(event)
    with monkeypatch.context() as patch:
        patch.setattr(loop, "time", lambda: deadline + 1)
        remaining = [chunk async for chunk in stream]
    if event == "delta":
        assert len(remaining) == 1 and "chat_timeout" in remaining[0]
    else:
        assert not remaining


async def test_chat_deadline_includes_ongoing_deltas_and_releases_session(client, models, monkeypatch):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    closed = asyncio.Event()

    async def trickle(messages):
        try:
            # Keep data flowing until cancelled, even when short sleeps wake early.
            while True:
                yield "半句"
                await asyncio.sleep(.01)
        finally:
            closed.set()

    with monkeypatch.context() as patch:
        patch.setattr(main, "CHAT_SECONDS", .06, raising=False)
        patch.setattr(cloud, "stream_chat", trickle)
        result = events(await asyncio.wait_for(ask(client, token, "a", "慢问题"), timeout=3))
        assert result[0][0] == "delta" and result[-1][0] == "error"
        assert all(kind == "delta" for kind, _ in result[:-1])
        assert result[-1][1]["code"] == "chat_timeout" and closed.is_set()
    assert events(await ask(client, token, "a", "下一题"))[-1][0] == "done"
    assert len(models.messages[-1]) == 2


async def test_previews_are_small_and_only_for_visible_assets(client):
    card = (await client.get("/api/artifacts")).json()[0]
    examples = (await client.get("/api/examples")).json()
    for entry in [card, *examples]:
        response = await client.get(entry["preview"])
        assert response.status_code == 200 and response.headers["content-type"] == "image/webp"
        assert max(Image.open(BytesIO(response.content)).size) <= 420
    assert (await client.get("/api/previews/gallery/hidden.png")).status_code == 404
    assert (await client.get("/api/previews/examples/private.png")).status_code == 404


async def test_cancelled_stream_closes_provider_and_accepts_next_turn(client, models, monkeypatch):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    started, closed = asyncio.Event(), asyncio.Event()

    async def pause(messages):
        try:
            yield "未完成"
            started.set()
            await asyncio.sleep(10)
        finally:
            closed.set()

    with monkeypatch.context() as patch:
        patch.setattr(cloud, "stream_chat", pause)
        request = asyncio.create_task(ask(client, token, "a", "停下"))
        await asyncio.wait_for(started.wait(), timeout=3)
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
        await asyncio.wait_for(closed.wait(), timeout=1)
    assert events(await ask(client, token, "a", "继续"))[-1][0] == "done"
    assert len(models.messages[-1]) == 2


@pytest.mark.parametrize("disconnected_at", ["http.response.start", "http.response.body"])
async def test_disconnect_during_send_releases_visit_immediately(client, models, monkeypatch, disconnected_at):
    # The transport can disappear before the guide is first iterated, or between two yields.
    from fastapi.middleware.asyncexitstack import AsyncExitStackMiddleware
    from starlette.requests import ClientDisconnect

    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    question = {"artifact_id": "a", "id": token, "question": "中断", "chat_mode": "deepseek"}
    scope = {"type": "http", "asgi": {"spec_version": "2.4"}, "method": "POST",
             "headers": [(b"content-type", b"application/json")], "path": "/api/chat",
             "query_string": b"", "app": main.app}

    async def receive():
        return {"type": "http.request", "body": json.dumps(question).encode()}

    async def send(message):
        if message["type"] == disconnected_at:
            raise OSError("client disconnected")

    closed = asyncio.Event()

    async def incomplete(messages):
        try:
            yield "未完成"
        finally:
            closed.set()

    with monkeypatch.context() as patch, pytest.raises(ClientDisconnect):
        patch.setattr(cloud, "stream_chat", incomplete)
        await AsyncExitStackMiddleware(main.app.router)(scope, receive, send)
    if disconnected_at == "http.response.body":
        assert closed.is_set()
    assert not main.app.state.visits.get(token).busy
    assert events(await ask(client, token, "a", "下一问"))[-1][0] == "done"
    assert len(models.messages[-1]) == 2
