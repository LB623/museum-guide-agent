"""Validate the curated corpus. Optionally check an offline export of source pages.

The collector never follows article links automatically. A comparison illustration
in a museum article can be from a different institution.
"""

from argparse import ArgumentParser
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

from PIL import Image


DATA = Path(__file__).resolve().parents[1] / "data"
HOST = "https://www.chnmus.net"


def compact(value):
    return "".join(value.split())


class MuseumPage(HTMLParser):
    """Select photo links and text from the museum's archived HTML."""

    def __init__(self, text):
        super().__init__()
        self.parts = []
        self.photos = set()
        self.feed(text)
        self.close()
        self.text = compact("".join(self.parts))

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag != "img":
            return
        src = dict(attrs).get("src") or ""
        if src.startswith("/images/"):
            src = "/webfile" + src
        self.photos.add(urljoin(HOST, src))


def check_pages(item, folder):
    pages = {}
    for part in item["passages"]:
        page_id = urlsplit(part["url"]).query.split("=")[1]
        if page_id not in pages:
            file = folder / (page_id + ".html")
            pages[page_id] = MuseumPage(file.read_text("utf-8"))
        if compact(part["text"]) not in pages[page_id].text:
            raise ValueError(f"{item['name']} 段落需人工核实，来源 {page_id}")
    for image in item["images"]:
        if not any(image["source"] in p.photos for p in pages.values()):
            raise ValueError(f"{image['file']} 未见于关联的来源页面")


def validate(data=DATA, pages=None):
    items = json.loads((data / "catalog.json").read_text("utf-8"))
    required = "id name dynasty period category dimensions origin summary".split()
    sums = {}
    for line in (data / "SHA256SUMS").read_text("ascii").splitlines():
        digest, name = line.split("  ", 1)
        sums[name] = digest
    seen, paths, documents = set(), set(), set()
    for item in items:
        key = item["id"]
        if key in seen or not re.fullmatch(r"[a-z0-9-]+", key):
            raise ValueError(f"重复或无效的馆藏标识 {key}")
        seen.add(key)
        if (any(not item[attr].strip() for attr in required)
                or not item["images"] or not item["passages"]):
            raise ValueError(f"{key} 缺少资料")
        for passage in item["passages"]:
            source = passage["url"]
            if (not passage["text"].strip() or not passage["title"].strip()
                    or not re.fullmatch(re.escape(HOST) + r"/ch/[a-zA-Z/]+/details\.html\?id=\d+", source)):
                raise ValueError(f"{key} 资料出处不完整")
            documents.add(source)
        for image in item["images"]:
            name = image["file"]
            path = (data / name).resolve()
            if (path.parent != data / "images" or name in paths
                    or not image["source"].startswith(HOST + "/webfile/")
                    or not image["caption"].strip()):
                raise ValueError(f"{key} 图片信息无效 {name}")
            if sha256(path.read_bytes()).hexdigest() != sums.get(name):
                raise ValueError(f"{name} 图片校验失败")
            with Image.open(path) as picture:
                picture.load()
            paths.add(name)
        if pages:
            check_pages(item, pages)
    actual = {f"images/{f.name}" for f in (data / "images").iterdir() if f.is_file()}
    if set(sums) != paths or paths != actual or len(set(sums.values())) != len(paths):
        raise ValueError("图片与清单不一致，或存在重复图片")
    paragraphs = sum(len(a["passages"]) for a in items)
    multi = sum(len(a["images"]) > 1 for a in items)
    print(f"通过 · {len(items)} 件 · {len(paths)} 图 · {multi} 件有多图 · "
          f"{paragraphs} 段 · {len(documents)} 个来源页")


if __name__ == "__main__":
    parser = ArgumentParser(description="校验本地藏品及可选的馆方网页快照")
    parser.add_argument("--pages", type=Path, help="包含 <馆方页面id>.html 的本地目录")
    validate(pages=parser.parse_args().pages)
