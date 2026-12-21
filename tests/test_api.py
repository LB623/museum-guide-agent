"""隔离的 API 集成测试。真实 SQLite、Qdrant、图片归一化与 ASGI，两个云端用测试替身。"""

import asyncio
import base64
import json
from contextlib import asynccontextmanager
from functools import partial
from io import BytesIO

import httpx
import pytest
from PIL import Image
from starlette.datastructures import State

from backend import CATALOG_VERSION, MUSEUM, catalog, cloud, index, main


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
    (data / "images").mkdir(parents=True)
    monkeypatch.delenv("NMC_DEMO", raising=False)
    rows = []
    for key, name, dynasty, colors in [
        ("a", "甲器", "宋", ["red", "#ff0010"]),
        ("b", "乙器", "唐", ["lime"]),
        ("nmc-owl", "鸮尊", "商", ["blue"]),
    ]:
        images = []
        url = f"https://example.org/{key}"
        for i, color in enumerate(colors):
            file = f"images/{key}-{i}.png"
            (data / file).write_bytes(photo(color))
            images.append({"file": file, "caption": f"角度{i}", "source": url})
        rows.append({
            "id": key, "name": name, "period": dynasty + "代", "dynasty": dynasty,
            "category": "青铜器" if key == "nmc-owl" else "陶器",
            "museum": "中国国家博物馆", "aliases": ["妇好鸮尊"] if key == "nmc-owl" else [],
            "dimensions": "口径 7 厘米" if key == "b" else "高 5 厘米", "origin": "测试",
            "warning": "请核对同墓成对器" if key == "nmc-owl" else "", "summary": name + "概览",
            "images": images,
            "passages": [{"title": name + "来源", "text": name + "资料", "url": url}],
        })
    (data / "catalog.json").write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setattr(main.app, "state", State())
    monkeypatch.setattr(main, "DATA", data)
    monkeypatch.setattr(main, "read_catalog", partial(catalog.read_catalog, data, runtime))
    monkeypatch.setattr(main, "Index", partial(index.Index, path=runtime / "qdrant"))
    monkeypatch.setattr(index, "DATA", data)
    images = next(route.app for route in main.app.routes if getattr(route, "name", None) == "images")
    monkeypatch.setattr(images, "directory", data / "images")
    monkeypatch.setattr(images, "all_directories", [data / "images"])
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
        assert await main.app.state.index.build() == 7
        models.inputs.clear()
        yield session


def recognize(client, color):
    return client.post("/api/recognitions", files={"file": ("upload.png", photo(color), "image/png")})


def ask(client, token, key, question="它有多高？", **options):
    return client.post("/api/chat", json={"id": token, "artifact_id": key, "question": question, **options})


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
        assert (await recognize(client, "red")).status_code == 503
        assert not models.inputs


async def test_resume_build_and_reopen_without_duplicate_vectors(models, tmp_path):
    async with local_app():
        idx = main.app.state.index
        assert await idx.build(limit=1) == 3
        assert not idx.ready(index.IMAGES)
        assert await idx.build() == 4
        assert len(models.inputs) == 7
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
    assert response.json() == {"status": "unmatched", "id": None, "candidates": []}
    assert not main.app.state.visits.items

    async def down(**kwargs):
        raise cloud.CloudError("embedding_network", "向量服务连接中断。")

    monkeypatch.setattr(cloud, "embed", down)
    response = await recognize(client, "red")
    assert response.status_code == 503 and "中断" in response.json()["detail"]
    assert not models.messages and not main.app.state.visits.items


async def test_confirm_only_offered_candidates_once(client, models):
    case = (await recognize(client, "yellow")).json()
    token = case["id"]
    assert case["status"] == "confirm"
    assert sorted(row["id"] for row in case["candidates"]) == ["a", "b"]
    url = f"/api/recognitions/{token}/confirm"
    assert (await ask(client, token, "a")).status_code == 409
    assert (await client.post(url, json={"artifact_id": "nmc-owl"})).status_code == 409
    assert (await client.post(url, json={"artifact_id": "b"})).status_code == 200
    assert (await client.post(url, json={"artifact_id": "a"})).status_code == 409
    assert (await ask(client, token, "a")).status_code == 409
    assert not models.messages
    assert events(await ask(client, token, "b"))[-1][0] == "done"
    # 即使余弦接近 1，易混的同名器也应确认。
    assert (await recognize(client, "blue")).json()["status"] == "confirm"


async def test_followup_photo_sources_and_visit_isolation(client, models):
    hit = (await recognize(client, "red")).json()
    assert hit["status"] == "matched" and [c["id"] for c in hit["candidates"]] == ["a"]
    token = hit["id"]
    first = events(await ask(client, token, "a", "甲器的纹饰呢？"))
    assert [kind for kind, packet in first] == ["delta", "delta", "done"]
    assert "".join(packet["text"] for kind, packet in first if kind == "delta") == "测试回答"
    assert first[-1][1]["sources"] == [{"title": "甲器来源", "url": "https://example.org/a"}]
    assert [p["text"] for p in first[-1][1]["passages"]] == ["甲器资料"]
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


async def test_preview_of_paired_owl_before_confirm_and_reject(client, models):
    response = (await recognize(client, "blue")).json()
    assert response["status"] == "confirm"
    candidate, = response["candidates"]
    assert candidate["museum"] == "中国国家博物馆"
    assert "成对" in candidate["warning"]
    token = response["id"]
    assert (await ask(client, token, "nmc-owl")).status_code == 409
    await client.delete("/api/visits/" + token)
    assert (await ask(client, token, "nmc-owl")).status_code == 410
    assert not models.messages


@pytest.mark.parametrize("mode", ["absent", "unready", "timeout", "broken_index", "top3"])
async def test_evidence_is_local_complete_and_scoped(client, models, mode, monkeypatch):
    state = main.app.state
    a = state.records["a"]
    a.dimensions = "通高101.9厘米"
    a.passages = [catalog.Passage(id=f"a/p/{i}", artifact_id="a", position=i,
                                  title=f"摘录{i}", text=text, url=f"https://example.org/a/{i // 3}")
                  for i, text in enumerate(("通高101.9厘米", "第一段", "第二段", "高102厘米"))]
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
    done = events(await ask(client, token, a.id, "它有多高？"))[-1]
    assert done[0] == "done"
    assert bool(models.inputs) == (mode in ("timeout", "broken_index", "top3"))
    assert {s["url"] for s in done[1]["sources"]} == {a.passages[0].url, a.passages[-1].url}
    evidence = [p["text"] for p in done[1]["passages"]]
    assert len(evidence) == len(a.passages)
    assert all(p in models.messages[-1][0]["content"] for p in evidence)
    assert "101.9" in "".join(evidence) and "102" in "".join(evidence)
    assert "乙器" not in models.messages[-1][0]["content"]


@pytest.mark.parametrize("q", ["青铜器商", "商代", " 商 ", "鸮", "妇好鸮尊", "尊商", "瓷器", ""])
async def test_search_within_fields_only(client, q):
    records = main.app.state.records
    response = await client.get("/api/artifacts", params={"q": q})
    assert [row["id"] for row in response.json()] == [
        a.id for a in records.values() if any(q.strip() in x for x in (a.name,a.period,a.category,a.dynasty,*a.aliases))
    ]


async def test_chat_fault_does_not_commit_half_answer_or_block_retry(client, models, monkeypatch):
    token = (await recognize(client, "red")).json()["id"]

    async def interrupted(messages):
        yield "半句话"
        raise cloud.CloudError("chat_network", "讲解中断。")

    with monkeypatch.context() as patch:
        patch.delenv("DEEPSEEK_API_KEY")
        assert (await ask(client, token, "a")).status_code == 503
        assert (await client.get("/api/artifacts/a")).status_code == 200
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
    hit = (await client.post("/api/recognitions", files={"file": ("rotated.jpg", data.getvalue())})).json()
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


async def test_short_english_and_failed_rewrite_preserve_original(client, models, monkeypatch):
    token = (await client.post("/api/visits", json={"artifact_id": "a"})).json()["id"]
    first = events(await ask(client, token, "a"))[-1][1]
    visit = main.app.state.visits.items[token]
    turn_id = first["turn_id"]
    snapshot = visit.turns[turn_id]
    response = "高约 5 厘米。" + "示例细节" * 25

    async def provider(messages):
        yield response

    monkeypatch.setattr(cloud, "stream_chat", provider)
    short = events(await ask(client, token, "a", style="快速浏览", rewrite_of=turn_id))
    assert short[0][1]["text"] == "高约 5 厘米。" and short[-1][1] == first
    response = "The height is 5 cm."
    english = events(await ask(client, token, "a", style="英文", rewrite_of=turn_id))
    assert "甲器" in english[0][1]["text"] and response in english[0][1]["text"]
    response = "中文"
    failed = events(await ask(client, token, "a", style="英文", rewrite_of=turn_id))
    assert [event for event, _ in failed] == ["error"]
    assert visit.turns == {turn_id: snapshot} and len(visit.history) == 2


async def test_comparison_is_ordered_scoped_and_independent(client, models):
    async def compare(*ids):
        return await client.post("/api/comparisons", json={"artifact_ids": ids})

    for invalid in (("a",), ("b", "b"), ("a", "b", "nmc-owl", "a")):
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
    new = (await compare("b", "nmc-owl")).json()["id"]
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
    (data / "images/hidden.png").write_bytes(photo("white"))
    assert (await client.get("/images/hidden.png")).status_code == 404
    samples = data / "eval"
    samples.mkdir()
    historical = data.parent / "eval"
    historical.mkdir()
    (historical / "older.png").write_bytes(photo("red"))
    (samples / "new.png").write_bytes(photo("blue"))
    (samples / "private.png").write_bytes(photo("yellow"))
    rows = [{"file": file, "url": "https://example.org", "credit": "test", "license": "CC0",
             "description": file, "example": show}
            for file, show in [("older.png", True), ("new.png", True), ("private.png", False), ("../x.jpg", True)]]
    (samples / "cases.json").write_text(json.dumps(rows))
    examples = (await client.get("/api/examples")).json()
    assert [item["description"] for item in examples] == ["older.png", "new.png"]
    assert (await client.get(examples[0]["path"])).content == photo("red")
    assert (await client.get(examples[1]["path"])).content == photo("blue")
    assert (await client.get("/api/examples/private.png")).status_code == 404


async def test_tour_intent_accepts_only_known_themes_and_stops(client, monkeypatch):
    question = {"request": "六分钟，先看鸮尊，想看青铜器"}
    result = {"theme": "青铜器", "first": "nmc-owl", "minutes": 6}

    async def provider(messages):
        assert "nmc-owl" in messages[0]["content"] and messages[1]["content"] == question["request"]
        yield json.dumps(result)

    monkeypatch.setattr(cloud, "stream_chat", provider)
    assert (await client.post("/api/tour-intent", json=question)).json() == result
    result["first"] = "unknown"
    assert (await client.post("/api/tour-intent", json=question)).json() == {}
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    assert (await client.post("/api/tour-intent", json=question)).status_code == 503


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
