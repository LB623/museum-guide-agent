"""No live connections or museum assets are required."""
from hashlib import sha256
from io import BytesIO
from PIL import Image
import json
from pathlib import Path
import sys

import httpx
import pytest

from scripts import launcher, restore_images as tool


URL = "https://www.chnmuseum.cn/zp/zpml/kgfjp/202008/P020220830588239385004.jpg"
BODY = b"test-only-local-file"


def fixture_data(data, name="nmc/nmc-123456.jpg", url=URL):
    row = {"images": [{"file": name, "source": url}]}
    (data / "catalog.json").write_text(json.dumps([row]), "utf-8")
    (data / "nmc").mkdir()
    (data / "nmc/SHA256SUMS").write_text(f"{sha256(BODY).hexdigest()}  {name}\n", "ascii")
    return data / name


def test_repository_manifest():
    files = tool.manifest(tool.DATA)
    assert len(files) == 247
    assert sum(r.original is None for r in files) == 49


@pytest.mark.parametrize("answers, expected", [
    (["1", '"D:/备份 资料/nmc"'], {"from_dir": Path("D:/备份 资料/nmc")}),
    (["2"], {"download_images": True}),
    ([""], None),
    (["1", ""], None),
    (["3"], None),
])
def test_interactive_mode(monkeypatch, answers, expected):
    calls = []
    monkeypatch.setattr(sys, "argv", ["restore_images.py", "--interactive", "--retries", "1"])
    monkeypatch.setattr("builtins.input", lambda prompt: answers.pop(0))
    monkeypatch.setattr(tool, "restore", lambda **kwargs: calls.append(kwargs) or 0)
    assert tool.main() == 0
    assert calls == ([dict(expected, retries=1)] if expected else [])


def test_launcher_asks_to_restore_missing_files(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    data = tmp_path / "data"
    (data / "nmc").mkdir(parents=True)
    (data / "nmc/SHA256SUMS").touch()
    rows = [{"images": [{"file": f"nmc/{i}.jpg"}],
             "parts": [{"image": {"file": f"nmc/{i}-01.jpg"}}]} for i in range(9)]
    (data / "catalog.json").write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(SystemExit, match="缺少 18 张.*恢复馆藏图片"):
        launcher.check_gallery(False)
    for i in range(8):
        (data / f"nmc/{i}.jpg").touch()
        (data / f"nmc/{i}-01.jpg").touch()
    launcher.check_gallery(True)
    with pytest.raises(SystemExit, match="缺少 2 张.*恢复馆藏图片"):
        launcher.check_gallery(False)
    (data / "nmc/8.jpg").touch()
    with pytest.raises(SystemExit, match="缺少 1 张.*恢复馆藏图片"):
        launcher.check_gallery(False)
    (data / "nmc/8-01.jpg").touch()
    launcher.check_gallery(False)


@pytest.mark.parametrize("source", [
    "https://www.chnmuseum.cn/zx/gbxw/202603/W020260311521536241197.jpg",
    "https://www.chnmuseum.cn/portals/0/web/zt/nmcinthesky/img/b3.jpg",
    "https://www.chnmuseum.cn/portals/0/web/zt/nmcinthesky/img/i3.jpg",
    "https://www.chnmuseum.cn/portals/0/web/zt/nmcinthesky/img/i4.jpg",
])
def test_independent_closeup(tmp_path, source):
    fixture_data(tmp_path, name="nmc/nmc-000001-01.jpg", url=source)
    entry, = tool.manifest(tmp_path)
    assert not entry.original and entry.url == source


def test_opt_in_and_offline(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("offline operation tried to create an HTTP client")

    monkeypatch.setattr(httpx, "Client", no_network)
    monkeypatch.setattr(sys, "argv", ["restore_images.py"])
    with pytest.raises(SystemExit, match="2"):
        tool.main()
    target = fixture_data(tmp_path)
    source = tmp_path / "licensed"
    source.mkdir()
    original = source / target.name
    original.write_bytes(BODY)
    assert tool.restore(tmp_path, from_dir=source) == 0
    assert target.read_bytes() == BODY
    original.write_bytes(b"modified")
    assert tool.restore(tmp_path, from_dir=source) == 0
    target.write_bytes(b"keep")
    assert tool.restore(tmp_path, from_dir=source) == 1
    assert target.read_bytes() == b"keep"


def test_concurrent_writer(tmp_path):
    target = tmp_path / "occupied.jpg"
    target.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        tool.publish(target, BODY)
    assert target.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("name,url", [
    ("../object.jpg", URL),
    ("nmc/../nmc-123456.jpg", URL),
    ("nmc/nmc-123456.jpg", URL.replace("https:", "http:")),
    ("nmc/nmc-123456.jpg", URL.replace(".cn/", ".cn.invalid/")),
    ("nmc/nmc-123456.jpg", URL.replace(".cn/", ".cn@external.invalid/")),
    ("nmc/nmc-123456.jpg", URL.replace("202008", "..")),
    ("nmc/nmc-123456.jpg", URL.replace("202008", "%2e%2e")),
    ("nmc/nmc-123456.jpg", URL + "?next=https://example.org"),
])
def test_invalid_manifest(tmp_path, name, url):
    fixture_data(tmp_path, name, url)
    with pytest.raises(ValueError):
        tool.manifest(tmp_path)
    assert not (tmp_path / "nmc/nmc-123456.jpg").exists()


@pytest.mark.parametrize("status,content,calls,success", [
    (302, BODY, 1, False),
    (404, BODY, 1, False),
    (503, BODY, 2, True),
    (200, b"bad data", 1, False),
])
def test_mock_download(tmp_path, monkeypatch, status, content, calls, success):
    target = fixture_data(tmp_path)
    requests = []

    def handle(request):
        requests.append(str(request.url))
        assert str(request.url) == URL
        code = status if len(requests) == 1 else 200
        return httpx.Response(code, content=content, headers={"Location": "https://example.org/"})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    monkeypatch.setattr(tool, "sleep", lambda _: None)
    assert tool.restore(tmp_path, download_images=True, retries=1) == (0 if success else 1)
    assert len(requests) == calls
    assert target.exists() is success
    assert not list(Path(target.parent).glob("*.part"))
    if success:
        assert target.read_bytes() == BODY


def test_html_in_place_of_photo(tmp_path, monkeypatch, capsys):
    target = fixture_data(tmp_path)

    def verify(request):
        return httpx.Response(200, content=b"<html>verify</html>", headers={"Content-Type": "text/html"})

    client = httpx.Client(transport=httpx.MockTransport(verify))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    assert tool.restore(tmp_path, download_images=True) == 1
    assert "网页验证" in capsys.readouterr().err
    assert not target.exists()


def test_one_verified_download_restores_the_whole_and_detail(tmp_path, monkeypatch):
    buf = BytesIO()
    Image.new("RGB", (256, 256), "darkgreen").save(buf, "JPEG")
    original = buf.getvalue()
    crop = [40, 50, 200, 240]
    detail = tool.crop_bytes(BytesIO(original), crop)
    main, part = "nmc/nmc-000001.jpg", "nmc/nmc-000001-01.jpg"
    rows = [{"images": [{"file": main, "source": URL}], "parts": [
        {"image": {"file": part, "source": URL, "original": main, "crop": crop}}]}]
    (tmp_path / "catalog.json").write_text(json.dumps(rows))
    (tmp_path / "nmc").mkdir()
    (tmp_path / "nmc/SHA256SUMS").write_text(
        f"{sha256(original).hexdigest()}  {main}\n{sha256(detail).hexdigest()}  {part}", "ascii")
    requests = []

    def respond(request):
        requests.append(str(request.url))
        return httpx.Response(200, content=original)

    client = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    assert tool.restore(tmp_path, download_images=True) == 0
    assert requests == [URL]
    assert (tmp_path / main).read_bytes() == original
    assert (tmp_path / part).read_bytes() == detail
    rows[0]["parts"][0]["image"]["original"] = "nmc/nmc-000002.jpg"
    (tmp_path / "catalog.json").write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="局部图未关联"):
        tool.manifest(tmp_path)
