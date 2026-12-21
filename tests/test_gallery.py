"""Check the delivered gallery offline without ever opening the live Qdrant files."""
import json
import os
import socket

import httpx
import pytest
from starlette.datastructures import State

from backend import DATA, ROOT, main, catalog
from backend.index import decide


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.skipif(not (DATA / "images").exists(), reason="请先恢复本地馆方图片，再验证完整图库")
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
        assert state["configured"] == {"embedding": False, "chat": False}
        assert not state["images"] and not state["passages"]
        cards = (await client.get("/api/artifacts")).json()
        manifest = json.loads((DATA / "catalog.json").read_bytes())
        assert len(cards) == len(manifest) == state["count"] > 8
        assert state["museum"] == "中国国家博物馆"
        assert all(c["museum"] == state["museum"] and c["id"].startswith("nmc-") for c in cards)
        for alias, key in [("四羊方尊","nmc-siyang"), ("司母戊鼎","nmc-houmuwu"), ("大盂鼎","nmc-dayu")]:
            found = (await client.get("/api/artifacts", params={"q":alias})).json()
            assert [c["id"] for c in found] == [key]
        assert not (await client.get("/api/artifacts", params={"q":"贾湖骨笛"})).json()
        sources, photos = set(), set()
        for card in cards:
            doc = (await client.get("/api/artifacts/" + card["id"])).json()
            assert doc["passages"] and doc["sources"] and doc["images"]
            for image in doc["images"]:
                image_response = await client.get(image["url"])
                assert image_response.status_code == 200
                assert image_response.headers["content-type"].startswith("image/")
                photos.add(image["url"])
            sources.update(p["url"] for p in doc["passages"])
        assert photos == {"/" + i["file"] for a in manifest for i in a["images"]}
        assert sources == {p["url"] for a in manifest for p in a["passages"]}
        assert all("chnmuseum.cn/" in src for src in sources)
        if (ROOT / "frontend/dist/index.html").exists():
            page = await client.get("/")
            assert page.status_code == 200 and "中国国家博物馆" in page.text
        examples = (await client.get("/api/examples")).json()
        assert len(examples) == 4
        photo = (await client.get(examples[0]["path"])).content
        assert (await client.post("/api/recognitions", files={"file":("example.jpg",photo)})).status_code == 503
        assert (await client.get("/api/examples/cases.json")).status_code == 404
        for path in ("/.env", "/runtime/catalog.db", "/data/catalog.json", "/backend/cloud.py"):
            assert (await client.get(path)).status_code == 404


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
    for key in ["nmc-owl", "nmc-basin", "nmc-dragon"]:
        assert decide([(key, .999)]) == ("confirm", [key])
