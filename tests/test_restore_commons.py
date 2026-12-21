"""No live connections or museum assets are required."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

import httpx
import pytest
from PIL import Image

from scripts import check_commons as collect_catalog
from scripts import restore_commons as tool


URL = "https://upload.wikimedia.org/wikipedia/commons/7/79/Example.jpg"
SOURCE = "https://commons.wikimedia.org/wiki/File:Example.jpg"
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
ARTICLE = "https://www.chnmuseum.cn/zp/zpml/kgfjp/202108/t20210806_250991.shtml"


def image_bytes(color):
    buf = BytesIO()
    Image.new("RGB", (120, 90), color).save(buf, "JPEG")
    return buf.getvalue()


BODY = image_bytes("red")


def fixture_data(data, name="images/object.jpg", url=URL, **overrides):
    image = {"file": name, "download": url, "source": SOURCE, "license": LICENSE, "credit": "test",
             "caption": "正面", **overrides}
    row = {"id": "nmc-object", "name": "甲器", "museum": "中国国家博物馆", "period": "商代",
           "dynasty": "商", "category": "青铜器", "dimensions": "资料未载", "origin": "资料未载",
           "summary": "测试", "images": [image],
           "passages": [{"text": "测试摘录", "title": "甲器图录", "url": ARTICLE}]}
    (data / "catalog.json").write_text(json.dumps([row]), "utf-8")
    (data / "commons.sha256").write_text(f"{sha256(BODY).hexdigest()}  {name}\n", "ascii")
    return data / name


def test_repository_manifest():
    items = json.loads((tool.DATA / "catalog.json").read_bytes())
    assert len(tool.manifest(tool.DATA)) == sum(len(item["images"]) for item in items) >= 8
    assert all(item["museum"] == "中国国家博物馆" and item["images"] for item in items)
    assert tool.manifest(tool.DATA, evaluation=True)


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
    ("images/../object.jpg", URL),
    ("images/object.jpg", URL.replace("https:", "http:")),
    ("images/object.jpg", URL.replace(".org/", ".org.invalid/")),
    ("images/object.jpg", URL.replace(".org/", ".org@external.invalid/")),
    ("images/object.jpg", URL.replace("79", "..")),
    ("images/object.jpg", URL.replace("79", "%2e%2e")),
    ("images/object.jpg", URL.replace("Example", "Other")),
    ("images/object.jpg", URL + "?next=https://example.org"),
])
def test_invalid_manifest(tmp_path, name, url):
    fixture_data(tmp_path, name, url)
    with pytest.raises(ValueError):
        tool.manifest(tmp_path)
    assert not (tmp_path / "images").exists()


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


@pytest.mark.parametrize("fields", [
    {"credit": "   "}, {"license": "https://creativecommons.org/licenses/by-nc/4.0/"},
    {"caption": ""}, {"source": "https://www.chnmus.net/images/Example.jpg"},
    {"source": "https://commons.wikimedia.org/wiki/File:Other.jpg"},
])
def test_rejects_incomplete_attribution_or_mismatched_source(tmp_path, fields):
    fixture_data(tmp_path, **fields)
    with pytest.raises(ValueError):
        tool.manifest(tmp_path)


def test_thumbnail_filename_is_the_same_as_its_source(tmp_path):
    url = "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/79/%22Yu%22_Ding.jpg/1280px-%22Yu%22_Ding.jpg"
    source = 'https://commons.wikimedia.org/wiki/File%3A"Yu"%20Ding.jpg'
    fixture_data(tmp_path, url=url, source=source)
    assert tool.manifest(tmp_path)[0][1] == url
    fixture_data(tmp_path, url=url.replace("1280px-%22Yu%22", "1280px-Other"), source=source)
    with pytest.raises(ValueError):
        tool.manifest(tmp_path)


def test_new_evaluation_photos_restore_separately_and_do_not_leak(tmp_path):
    target = fixture_data(tmp_path)
    target.parent.mkdir()
    target.write_bytes(BODY)
    folder = tmp_path / "eval"
    folder.mkdir()
    source = tmp_path / "supplied"
    source.mkdir()
    fresh = image_bytes("blue")
    (source / "new.jpg").write_bytes(fresh)
    row = {"file": "new.jpg", "artifact_id": "nmc-object", "description": "独立视角",
           "url": SOURCE.replace("Example", "Fresh"), "download": URL.replace("Example", "Fresh"),
           "credit": "test", "license": "https://creativecommons.org/publicdomain/zero/1.0/"}
    (folder / "photos.json").write_text(json.dumps([row]), "utf-8")
    (folder / "SHA256SUMS").write_text(f"{sha256(fresh).hexdigest()}  new.jpg\n", "ascii")
    assert tool.restore(tmp_path, evaluation=True, from_dir=source) == 0
    assert (folder / "new.jpg").read_bytes() == fresh and target.read_bytes() == BODY
    collect_catalog.validate(tmp_path)
    (folder / "new.jpg").write_bytes(BODY)
    (folder / "SHA256SUMS").write_text(f"{sha256(BODY).hexdigest()}  new.jpg\n", "ascii")
    with pytest.raises(ValueError, match="评测图与参考图重复"):
        collect_catalog.validate(tmp_path)


def test_local_museum_pages_and_integrity(tmp_path):
    target = fixture_data(tmp_path)
    target.parent.mkdir()
    target.write_bytes(BODY)
    page = tmp_path / ARTICLE.split("/")[-1]
    page.write_text("<p>测 试<br>摘录</p>", "utf-8")
    collect_catalog.validate(tmp_path, pages=tmp_path)
    page.write_text("没有这一段", "utf-8")
    with pytest.raises(ValueError, match="摘录需人工核实"):
        collect_catalog.validate(tmp_path, pages=tmp_path)
    target.write_bytes(b"bad")
    with pytest.raises(ValueError, match="校验失败"):
        collect_catalog.validate(tmp_path)
    path = tmp_path / "catalog.json"
    path.write_text(path.read_text("utf-8").replace("www.chnmuseum.cn", "www.chnmus.net"), "utf-8")
    with pytest.raises(ValueError, match="国博资料出处不完整"):
        collect_catalog.validate(tmp_path)
