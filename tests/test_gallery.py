"""Check the delivered gallery offline without ever opening the live Qdrant files."""
from io import BytesIO
import os
from PIL import Image
import socket

import httpx
import pytest
from starlette.datastructures import State

from backend import DATA, ROOT, main, catalog, semantic
from backend.index import decide
from backend.evaluate import transformed


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_offline_delivery(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        raise AssertionError("offline browsing may not connect to the network")

    def unavailable(*args, **kwargs):
        raise RuntimeError("simulate unavailable index")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(main.app, "state", State())
    monkeypatch.setattr(main, "read_catalog", lambda: catalog.read_catalog(DATA, tmp_path))
    monkeypatch.setattr(main, "Index", unavailable)
    for key in ("DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    async with main.lifespan(main.app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://testserver") as client:
        state = (await client.get("/api/status")).json()
        assert not state["local_semantic"]
        assert state["configured"] == {"embedding": False, "chat": False}
        assert not state["images"] and not state["passages"]
        cards = (await client.get("/api/artifacts")).json()
        assert len(cards) >= 35 and len(cards) == state["count"]
        assert state["local"] and state["museum"] == catalog.MUSEUM
        for alias, key in [("四羊方尊", "nmc-250991"), ("司母戊鼎", "nmc-247255"), ("大盂鼎", "nmc-247375")]:
            found = (await client.get("/api/artifacts", params={"q": alias})).json()
            assert [c["id"] for c in found] == [key]
        assert not (await client.get("/api/artifacts", params={"q": "贾湖骨笛"})).json()
        first = cards[0]
        filters = {k: first[k] for k in ["dynasty", "material", "category"]}
        filters["q"] = first["name"]
        assert [r["id"] for r in (await client.get("/api/artifacts", params=filters)).json()] == [first["id"]]
        filters["material"] = "库外材料"
        assert (await client.get("/api/artifacts", params=filters)).json() == []
        sources, photos, parts = set(), set(), set()
        for card in cards:
            doc = (await client.get("/api/artifacts/" + card["id"])).json()
            assert doc["passages"] and doc["sources"] and doc["images"] and doc["parts"]
            assert len(doc["parts"]) == card["part_count"]
            assert card["museum"] == catalog.MUSEUM
            for part in doc["parts"]:
                assert part["text"] and part["tags"] and part["url"].startswith("https://www.chnmuseum.cn/")
                assert part["id"] not in parts
                parts.add(part["id"])
            for image in [*doc["images"], *(p["image"] for p in doc["parts"])]:
                image_response = await client.get(image["url"])
                assert image_response.status_code == 200
                assert image_response.headers["content-type"].startswith("image/")
                assert image["url"].startswith("/nmc/")
                photos.add(image["url"])
            sources.update(p["url"] for p in doc["passages"])
        assert len(photos) == state["photo_count"] and len(sources) >= len(cards)
        assert len(parts) == state["part_count"]
        if (ROOT / "frontend/dist/index.html").exists():
            page = await client.get("/")
            assert page.status_code == 200 and catalog.MUSEUM in page.text
        examples = (await client.get("/api/examples")).json()
        assert len(examples) == 8
        for example in examples[4:]:
            assert example["credit"] and example["description"] and example["license"]
            assert (await client.get(example["path"])).status_code == 200
        for example in examples[:4]:
            photo = (await client.get(example["path"])).content
            hit = (await client.post("/api/recognitions", files={"file": ("x.jpg", photo)})).json()
            assert hit["status"] == "matched"
            row, = hit["candidates"]
            part = row["part"]
            assert example["name"] == row["name"] + " · " + (part["name"] if part else "整体")
            answer = await client.post("/api/chat", json={
                "id": hit["id"], "artifact_id": row["id"], "question": "这里有什么特点？"})
            assert (part["text"] if part else row["summary"]) in answer.text
        # A query cut from the original, recompressed and rotated has never
        # appeared in the reference set. Verify the geometric path and focus.
        doc = (await client.get("/api/artifacts/" + first["id"])).json()
        annotation = next(p for p in doc["parts"] if p["image"]["crop"])
        with Image.open(DATA / annotation["image"]["original"]) as im:
            query = transformed(im.crop(tuple(annotation["image"]["crop"])))
        result = (await client.post("/api/recognitions", files={"file": ("part.jpg", query)})).json()
        assert result["status"] == "matched"
        assert result["candidates"][0]["id"] == first["id"]
        assert result["candidates"][0]["part"]["id"] == annotation["id"]
        blank = BytesIO()
        Image.new("RGB", (512, 512), "gray").save(blank, "JPEG")
        result = (await client.post("/api/recognitions", files={"file": ("x.jpg", blank.getvalue())})).json()
        assert result == {"status": "unmatched", "id": None, "candidates": [], "engine": "local",
                          "notice": None, "adjudicated": False}
        # Verify the final response, including manual resolution, not only SIFT top-1.
        from backend.acceptance import audit
        report = await audit(client, main.app.state.records, include_transforms=False)
        gallery = report["summary"]["reference"]
        assert gallery["total"] == gallery["reachable"] == state["photo_count"]
        assert gallery["wrong_direct"] == 0
        assert gallery["confirm"] == 20  # the 3 protected records and their 17 details
        assert report["summary"]["outside"]["wrong_direct"] == 0
        assert report["summary"]["field"]["wrong_direct"] == 0
        assert report["summary"]["uncertain"]["total"] == 2
        assert report["summary"]["outside"]["total"] == 10
        assert report["summary"]["field"]["total"] == 9
        assert report["summary"]["field"]["direct"] >= 3
        assert report["summary"]["field"]["reachable"] >= 4
        for path in ("/.env", "/runtime/catalog.db", "/data/catalog.json", "/backend/cloud.py",
                     "/nmc/SHA256SUMS", "/api/examples/cases.json", "/eval/supplement/jin-2021.jpg",
                     "/images/lotus-hu.png"):
            assert (await client.get(path)).status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_optional_local_model_with_real_field_photos_and_misleading_visual_vote(monkeypatch, tmp_path):
    model = ROOT / "runtime/models/dinov2-small.onnx"
    if not model.is_file():
        pytest.skip("optional verified DINOv2 weights are not installed")

    async def choose_first(photo, references):
        return 1, False

    monkeypatch.setattr(semantic, "model_path", lambda: model)
    monkeypatch.setattr(main.app, "state", State())
    monkeypatch.setattr(main, "read_catalog", lambda: catalog.read_catalog(DATA, tmp_path))
    monkeypatch.setattr(main, "Index", lambda records: None)
    monkeypatch.setattr(main.cloud, "configured", lambda: {"embedding": True, "chat": False})
    monkeypatch.setattr(main.cloud, "choose_artifact", choose_first)
    async with main.lifespan(main.app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://testserver") as client:
        assert (await client.get("/api/status")).json()["local_semantic"]
        for name, key in [("nmc/eval/siyang-example.jpg", "nmc-250991"), ("eval/nmc-owl.jpg", "nmc-250872")]:
            photo = (DATA / name).read_bytes()
            result = (await client.post("/api/recognitions", data={"allow_cloud": "false"},
                                        files={"file": ("photo.jpg", photo)})).json()
            assert key in [c["id"] for c in result["candidates"]] and not result["adjudicated"]
        for name in ("henan-owl-2021", "henan-owl-2008", "cam-owl", "blind/kehuang-ding"):
            photo = (DATA / "eval" / (name + ".jpg")).read_bytes()
            result = (await client.post("/api/recognitions", data={"allow_cloud": "true"},
                                        files={"file": ("photo.jpg", photo)})).json()
            assert result["status"] == "confirm" and result["adjudicated"], name
            assert main.app.state.visits.get(result["id"]).selected is None


def test_dist_has_no_local_keys():
    for path in (ROOT / "frontend/dist").rglob("*"):
        if path.is_file():
            packed = path.read_bytes()
            for name in ("DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY"):
                key = os.getenv(name)
                if key and len(key) > 10 and key.encode() in packed:
                    raise AssertionError("Credential found in dist. Do not distribute.")


def test_candidate_boundary(monkeypatch):
    for key in ("MATCH_DIRECT", "MATCH_GAP", "MATCH_FLOOR"):
        monkeypatch.delenv(key, raising=False)
    assert decide([]) == ("unmatched", [])
    assert decide([("a", .73)]) == ("unmatched", [])
    assert decide([("a", .94), ("b", .93)]) == ("confirm", ["a", "b"])
    assert decide([("a", .94), ("b", .72)]) == ("matched", ["a"])
    for key in ["nmc-250872", "nmc-247218", "nmc-250793"]:
        assert decide([(key, .999)]) == ("confirm", [key])
