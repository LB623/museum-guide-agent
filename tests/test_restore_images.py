"""No live connections or museum assets are required."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import httpx
import pytest

from scripts import restore_images as tool


URL = "https://www.chnmus.net/webfile/images/201710/30/abc123.jpg"
BODY = b"test-only-local-file"


def fixture_data(data, name="images/object.jpg", url=URL):
    row = {"images": [{"file": name, "source": url}]}
    (data / "catalog.json").write_text(json.dumps([row]), "utf-8")
    (data / "SHA256SUMS").write_text(f"{sha256(BODY).hexdigest()}  {name}\n", "ascii")
    return data / name


def test_repository_manifest():
    assert len(tool.manifest(tool.DATA)) >= 30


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
    ("images/object.jpg", URL.replace(".net/", ".net.invalid/")),
    ("images/object.jpg", URL.replace(".net/", ".net@external.invalid/")),
    ("images/object.jpg", URL.replace("201710", "..")),
    ("images/object.jpg", URL.replace("201710", "%2e%2e")),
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
