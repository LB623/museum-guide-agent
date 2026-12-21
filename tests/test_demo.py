"""A checkout with the national museum catalog can boot without model credentials."""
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
    images = data / "images"
    shutil.copytree(backend.DATA / "images", images)
    shutil.copyfile(backend.DATA / "SHA256SUMS", data / "SHA256SUMS")
    (data / "eval").mkdir()
    shutil.copyfile(backend.DATA / "catalog.json", data / "catalog.json")
    # Any attempt to parse evaluation cases as part of startup will fail.
    (data / "eval/cases.json").write_text("not a gallery", encoding="utf-8")
    for name in ("DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "NMC_DEMO"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(backend, "RUNTIME", runtime)
    for module in (main, catalog, index):
        monkeypatch.setattr(module, "DATA", data)
    monkeypatch.setattr(main.app, "state", State())
    static = next(r.app for r in main.app.routes if getattr(r, "name", None) == "images")
    monkeypatch.setattr(static, "directory", images)
    monkeypatch.setattr(static, "all_directories", [images])
    return data, runtime


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_demo_boots_with_only_its_own_images_without_keys(checkout, monkeypatch):
    data, runtime = checkout
    monkeypatch.setenv("NMC_DEMO", "1")
    monkeypatch.setattr(socket.socket, "connect", lambda *_: pytest.fail("network call"))
    all_rows = json.loads((data / "catalog.json").read_bytes())
    rows = [a for a in all_rows if a["demo"]]
    expected = {"/" + im["file"]: dict(im, id=r["id"]) for r in rows for im in r["images"]}
    for a in all_rows:
        if not a["demo"]:
            for im in a["images"]:
                (data / im["file"]).unlink()
    async with main.lifespan(main.app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=main.app), base_url="http://testserver"
    ) as client:
        status = (await client.get("/api/status")).json()
        assert status["mode"] == "demo"
        assert status["count"] == 8
        assert status["configured"] == {"embedding": False, "chat": False}
        assert not status["images"] and not status["passages"]
        cards = (await client.get("/api/artifacts")).json()
        assert {a["id"] for a in cards} == {r["id"] for r in rows}
        for card in cards:
            detail = (await client.get("/api/artifacts/" + card["id"])).json()
            assert detail["sources"] and detail["passages"] and detail["summary"]
            assert card["cover"] == detail["images"][0]["url"]
            for image in detail["images"]:
                row = expected[image["url"]]
                assert image["source"] == row["source"] and image["credit"] == row["credit"] and image["license"]
                assert row["id"] == card["id"]
                assert (await client.get(image["url"])).content == (data / image["url"][1:]).read_bytes()
        photos = [e.value for e in main.app.state.index.data if e.collection == index.IMAGES]
        assert len(photos) == len(expected)
        assert {"/" + photo for photo in photos} == set(expected)
        assert (await client.get("/api/artifacts/jiahu-flute")).status_code == 404
        assert (await client.get("/images/lotus-hu.png")).status_code == 404
    runtime = runtime / backend.CATALOG_VERSION
    assert (runtime / "demo/catalog.db").is_file() and (runtime / "demo/qdrant").is_dir()
    assert not (runtime / "catalog.db").exists() and not (runtime / "qdrant").exists()


def test_full_and_demo_storage_and_integrity(checkout, monkeypatch):
    data, runtime = checkout
    rows = json.loads((data / "catalog.json").read_bytes())
    path = rows[0]["images"][0]["file"]
    runtime = runtime / backend.CATALOG_VERSION
    records = catalog.read_catalog()
    assert len(records) == len(rows)
    full = index.Index(records)
    full_db = (runtime / "full/catalog.db").read_bytes()
    try:
        monkeypatch.setenv("NMC_DEMO", "1")
        demo = index.Index(catalog.read_catalog())
        try:
            assert len(demo.records) == 8
            assert (runtime / "full/qdrant").is_dir() and (runtime / "demo/qdrant").is_dir()
            assert (runtime / "full/catalog.db").read_bytes() == full_db
        finally:
            demo.close()
    finally:
        full.close()
    monkeypatch.delenv("NMC_DEMO")
    (data / path).write_bytes(b"broken")
    with pytest.raises(ValueError, match="图片校验失败"):
        catalog.read_catalog()


def test_demo_rejects_evaluation_path(checkout, monkeypatch):
    data, _ = checkout
    monkeypatch.setenv("NMC_DEMO", "1")
    manifest = data / "catalog.json"
    rows = json.loads(manifest.read_bytes())
    next(r for r in rows if r["demo"])["images"][0]["file"] = "eval/cases.json"
    manifest.write_text(json.dumps(rows), "utf-8")
    with pytest.raises(ValueError, match="图片路径无效"):
        catalog.read_catalog()


def test_launcher_refuses_other_mode(monkeypatch):
    body = json.dumps({"version": backend.CATALOG_VERSION, "mode": "demo", "count": 8, "images": False, "passages": False,
                       "models": [], "configured": {"embedding": False, "chat": False}}).encode()
    response = SimpleNamespace(status=200, read=lambda _: body)
    conn = SimpleNamespace(request=lambda *_: None, getresponse=lambda: response, close=lambda: None)
    monkeypatch.setattr(launcher, "HTTPConnection", lambda *a, **kw: conn)
    assert launcher.is_gallery(demo=True)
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
