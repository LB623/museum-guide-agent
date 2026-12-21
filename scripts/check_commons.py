"""Offline checks for the National Museum of China catalog and licensed photographs.

Museum pages are evidence for the text. Photographs have their own Commons
attribution and download links, independently checked by restore_commons.
"""
from argparse import ArgumentParser
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from PIL import Image

if __package__:
    from .restore_commons import DATA, LIMIT, manifest
else:
    from restore_commons import DATA, LIMIT, manifest


MUSEUM = "中国国家博物馆"
ARTICLE = re.compile(
    r"https://www\.chnmuseum\.cn/(?:zp/zpml|portals/0/web/zt)/"
    r"(?:[\w-]+/)*[\w-]+(?:/|\.s?html(?:\?id=\d+)?)"
)


def compact(value):
    return "".join(value.split())


class MuseumPage(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.parts = []
        self.feed(text)
        self.close()
        self.text = compact("".join(self.parts))

    def handle_data(self, data):
        self.parts.append(data)


def check_pages(item, folder):
    pages = {}
    for part in item["passages"]:
        page = Path(urlsplit(part["url"]).path).name
        if page not in pages:
            pages[page] = MuseumPage((folder / page).read_text("utf-8"))
        if compact(part["text"]) not in pages[page].text:
            raise ValueError(f"{item['name']} 摘录需人工核实，来源 {page}")


def check_images(data, *, evaluation=False):
    folder = data / ("eval" if evaluation else "images")
    if folder.is_symlink():
        raise ValueError(f"图片目录不能是链接 {folder}")
    files = manifest(data, evaluation=evaluation)
    for name, _, digest in files:
        path = folder / name
        if (path.is_symlink() or not path.is_file() or path.stat().st_size > LIMIT
                or sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError(f"{path} 图片缺失、过大或校验失败")
        with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as picture:
            if (min(picture.size) < 64 or picture.width * picture.height > 32_000_000
                    or getattr(picture, "is_animated", False)):
                raise ValueError(f"{path} 图片尺寸超限或不是静态图")
            picture.load()
    actual = {p.name for p in folder.iterdir() if p.is_file() and
              (not evaluation or p.suffix.lower() in (".jpg", ".png", ".jpeg", ".webp"))}
    if actual != {name for name, _, _ in files}:
        raise ValueError(f"{folder} 图片文件与清单不一致")
    return {digest for _, _, digest in files}


def validate(data=DATA, pages=None):
    items = json.loads((data / "catalog.json").read_text("utf-8"))
    required = "id name dynasty period category dimensions origin summary".split()
    seen, documents, sources = set(), set(), set()
    for item in items:
        key = item["id"]
        if key in seen or not re.fullmatch(r"nmc-[a-z0-9-]+", key) or item.get("museum") != MUSEUM:
            raise ValueError(f"重复或无效的国博馆藏标识或收藏单位 {key}")
        seen.add(key)
        if (any(not item[attr].strip() for attr in required)
                or not item["images"] or not item["passages"]):
            raise ValueError(f"{key} 缺少资料")
        for passage in item["passages"]:
            source = passage["url"]
            if not passage["text"].strip() or not passage["title"].strip() or not ARTICLE.fullmatch(source):
                raise ValueError(f"{key} 国博资料出处不完整 {source}")
            documents.add(source)
        for image in item["images"]:
            source = unquote(image["source"]).replace(" ", "_")
            if source in sources:
                raise ValueError(f"{key} 重复参考图 {source}")
            sources.add(source)
        if pages:
            check_pages(item, pages)
    references = check_images(data)
    evaluation = set()
    photos = data / "eval/photos.json"
    if photos.exists():
        evaluation = check_images(data, evaluation=True)
        if references & evaluation:
            raise ValueError("评测图与参考图重复")
        for photo in json.loads(photos.read_text("utf-8")):
            source = unquote(photo["url"]).replace(" ", "_")
            if photo["artifact_id"] not in seen or source in sources:
                raise ValueError(f"{photo['file']} 评测图标识无效或图片与已用实拍重复")
            sources.add(source)
    paragraphs = sum(len(a["passages"]) for a in items)
    multi = sum(len(a["images"]) > 1 for a in items)
    print(f"国博校验通过 · {len(items)} 件 · {len(references)} 张参考图 · {multi} 件有多图 · "
          f"{paragraphs} 段 · {len(documents)} 个来源页 · {len(evaluation)} 张新增评测图")


if __name__ == "__main__":
    parser = ArgumentParser(description="离线校验国博藏品、图片及可选的馆方网页快照")
    parser.add_argument("--pages", type=Path, help="以馆方 URL 末段（含 .shtml 或 .html）为文件名的本地目录")
    try:
        validate(pages=parser.parse_args().pages)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
