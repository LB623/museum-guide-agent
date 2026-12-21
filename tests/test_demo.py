"""Demo reads the same verified records as full mode but keeps separate indices."""
import json
import shutil
import socket
import sys
from types import SimpleNamespace

import httpx
import pytest
from starlette.datastructures import State

import backend
from backend import catalog, index, main
from scripts import launcher


@pytest.fixture
def checkout(monkeypatch, tmp_path):
    data, runtime = tmp_path / "data", tmp_path / "runtime"
    shutil.copytree(backend.DATA / "nmc", data / "nmc")
    shutil.copyfile(backend.DATA / "catalog.json", data / "catalog.json")
    # Any attempt to parse the retired evaluation cases as a gallery will fail.
    (data / "eval").mkdir()
    (data / "eval/cases.json").write_text("not a gallery", encoding="utf-8")
    for name in ("DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for module in (main, catalog, index):
        monkeypatch.setattr(module, "DATA", data)
    monkeypatch.setattr(main.app, "state", State())
    static = next(r.app for r in main.app.routes if getattr(r, "name", None) == "nmc")
    monkeypatch.setattr(static, "directory", data / "nmc")
    monkeypatch.setattr(static, "all_directories", [data / "nmc"])
    return data, runtime / "nmc"


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_demo_boots_without_keys(checkout, monkeypatch):
    data, runtime = checkout
    monkeypatch.setenv("NMC_DEMO", "1")
    monkeypatch.setattr(socket.socket, "connect", lambda *_: pytest.fail("network call"))
    rows = json.loads((data / "catalog.json").read_bytes())
    expected = {i["file"] for row in rows[:8] for i in [*row["images"], *(p["image"] for p in row["parts"])]}
    async with main.lifespan(main.app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=main.app), base_url="http://testserver"
    ) as client:
        status = (await client.get("/api/status")).json()
        assert status["mode"] == "demo"
        assert status["count"] == 8 and status["local"] and status["photo_count"] == len(expected)
        assert status["configured"] == {"embedding": False, "chat": False}
        assert not status["images"] and not status["passages"]
        cards = (await client.get("/api/artifacts")).json()
        assert [a["id"] for a in cards] == [r["id"] for r in rows[:8]]
        for card in cards:
            detail = (await client.get("/api/artifacts/" + card["id"])).json()
            assert detail["sources"] and detail["passages"] and detail["summary"] and detail["parts"]
            assert card["cover"] == detail["images"][0]["url"]
            for image in [*detail["images"], *(p["image"] for p in detail["parts"])]:
                assert (await client.get(image["url"])).content == (data / image["url"][1:]).read_bytes()
        photos = [e.value for e in main.app.state.index.data if e.collection == index.IMAGES]
        assert set(photos) == expected
        assert (await client.get("/api/artifacts/" + rows[-1]["id"])).status_code == 404
        assert (await client.get("/" + rows[-1]["images"][0]["file"])).status_code == 404
    assert (runtime / "demo/catalog.db").is_file() and (runtime / "demo/qdrant").is_dir()
    assert (runtime / "demo/features.npz").is_file()
    assert not (runtime / "catalog.db").exists() and not (runtime / "qdrant").exists()


def test_full_and_demo_storage_and_integrity(checkout, monkeypatch):
    data, runtime = checkout
    rows = json.loads((data / "catalog.json").read_bytes())
    records = catalog.read_catalog()
    assert len(records) == len(rows)
    full = index.Index(records)
    full_db = (runtime / "catalog.db").read_bytes()
    try:
        monkeypatch.setenv("NMC_DEMO", "1")
        demo = index.Index(catalog.read_catalog())
        try:
            assert len(demo.records) == 8
            assert (runtime / "qdrant").is_dir() and (runtime / "demo/qdrant").is_dir()
            assert (runtime / "catalog.db").read_bytes() == full_db
        finally:
            demo.close()
    finally:
        full.close()
    monkeypatch.delenv("NMC_DEMO")
    (data / rows[0]["parts"][0]["image"]["file"]).write_bytes(b"broken")
    with pytest.raises(ValueError, match="图片校验失败"):
        catalog.read_catalog()


def test_demo_rejects_evaluation_path(checkout, monkeypatch):
    data, _ = checkout
    monkeypatch.setenv("NMC_DEMO", "1")
    manifest = data / "catalog.json"
    rows = json.loads(manifest.read_bytes())
    rows[0]["images"][0]["file"] = "eval/cases.json"
    manifest.write_text(json.dumps(rows), "utf-8")
    with pytest.raises(ValueError, match="图片路径无效"):
        catalog.read_catalog()


def test_launcher_refuses_other_mode(monkeypatch):
    body = json.dumps({"version": backend.CATALOG_VERSION, "museum": catalog.MUSEUM, "mode": "demo", "count": 8, "images": False, "passages": False,
                       "models": [], "configured": {"embedding": False, "chat": False}}).encode()
    response = SimpleNamespace(status=200, read=lambda _: body)
    conn = SimpleNamespace(request=lambda *_: None, getresponse=lambda: response, close=lambda: None)
    monkeypatch.setattr(launcher, "HTTPConnection", lambda *a, **kw: conn)
    assert launcher.is_gallery(demo=True)
    with monkeypatch.context() as patch:
        patch.setattr(backend, "CATALOG_VERSION", "other")
        with pytest.raises(SystemExit, match="旧版"):
            launcher.is_gallery(demo=True)
    with pytest.raises(SystemExit, match="另一模式"):
        launcher.is_gallery(demo=False)


@pytest.mark.parametrize("action", ["start", "index"])
def test_launcher_demo_flag(monkeypatch, action):
    monkeypatch.setenv("NMC_DEMO", "0")
    monkeypatch.setattr(launcher, "PORT", 0)
    monkeypatch.setattr(sys, "argv", ["launcher.py", action, "--demo", "--no-browser"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(launcher, "serve", lambda sock, browser, demo: int(browser or not demo))
    monkeypatch.setattr(launcher.subprocess, "run", lambda cmd, cwd: SimpleNamespace(
        returncode=int(cmd[1:] != ["-m", "backend.index", "--demo"])))
    assert launcher.main() == 0 and backend.is_demo()
