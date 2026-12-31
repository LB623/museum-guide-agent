"""Audit the curated National Museum collection offline, including reproducible crops."""
import argparse
from collections import Counter
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from PIL import Image

if __package__:
    from .restore_images import DATA, manifest, crop_bytes
else:
    from restore_images import DATA, manifest, crop_bytes

HOST = "https://www.chnmuseum.cn/"
SPECIAL = HOST + "portals/0/web/zt/nmcinthesky/wwlist.html"
PAGE = re.compile(re.escape(HOST) + r"(?:zp/zpml/(?:(?:kgfjp|csp)/)?|zx/gbxw/)\d{6}/t\d{8}_(\d+)\.shtml")
MEASUREMENT_PAGES = {
    "nmc-250991": {HOST + "Portals/0/web/zt/100n/news_content-11.html?id=47"},
    "nmc-247375": {HOST + "portals/0/web/zt/202106dayuding/index-back.html",
                   HOST + "Portals/0/web/zt/100n/guobao_content-1.html?id=23"},
}
REQUIRED = "id name dynasty period category dimensions origin summary material form usage craft decoration".split()


def check(ok, label):
    if not ok:
        raise ValueError(f"资料核对失败 · {label}")


def strings(values):
    return isinstance(values, list) and values and all(isinstance(x, str) and x.strip() for x in values)


def validate(data=DATA, pages=None):
    """pages can be an offline directory of <article number>.html snapshots."""
    data = Path(data).resolve()
    items = json.loads((data / "catalog.json").read_bytes())
    resources = manifest(data)
    by_file = {f"nmc/{r.name}": r for r in resources}
    check(set(by_file) == {p.relative_to(data).as_posix() for p in (data/"nmc").glob("*.jpg")},
          "图片目录与清单不一致")
    check(len({r.digest for r in resources}) == len(resources), "有重复图像")
    records, parts, urls = set(), set(), set()
    modes, counts = Counter(), Counter()
    shortest, sizes = None, []
    for item in items:
        key, title = item["id"], item["name"]
        check(key not in records and all(item[attr].strip() for attr in REQUIRED), key)
        records.add(key)
        check(strings(item["tags"]) and strings(item["aliases"]), key)
        check(item["museum"] == "中国国家博物馆" and item["images"] and item["parts"], key)
        check(len({p["name"] for p in item["parts"]}) == len(item["parts"]), title)
        pages_by_url = {}
        for entry in item["passages"]:
            url = entry["url"]
            match = PAGE.fullmatch(url)
            check((match or url == SPECIAL) and entry["text"].strip() and entry["title"].strip(), key)
            if "/zp/zpml/" in url:
                check(key == "nmc-" + match[1], url)
            urls.add(url)
            if pages and url not in pages_by_url:
                slug = match[1] if match else "wwlist"
                html = unescape((Path(pages) / (slug + ".html")).read_text("utf-8"))
                if url == SPECIAL:
                    html = html.split(f"<h2 >{title}</h2>")[-1].split("</div>")[0]
                    check("中国国家博物馆藏" in html, title)
                    html = title + html
                check(title in html and "中国国家博物馆" in html, url)
                if "/zp/zpml/" in url:
                    check(url in html and "馆藏精品" in html, title)
                pages_by_url[url] = html
        source = item["passages"][0]["url"]
        check("/zp/zpml/" in source, source)
        labels = set()
        for m in item.get("measurements", []):
            check(m["url"] in MEASUREMENT_PAGES.get(key, set()) | {source}
                  and m["label"] in {"高", "通高", "器身高"} and m["label"] not in labels
                  and m["title"].strip() and re.fullmatch(r"[0-9]+(?:[.][0-9]+)?厘米", m["value"]),
                  f"{key} 测量记录或来源异常")
            urls.add(m["url"])
            labels.add(m["label"])
        photos = [(i, source, "整体图") for i in item["images"]]
        counts[len(item["parts"])] += 1
        for part in item["parts"]:
            pid = part["id"]
            image = part["image"]
            check(pid.startswith(key+"-") and pid not in parts and part["text"].strip()
                  and strings(part["tags"]) and part["name"].strip(), pid)
            parts.add(pid)
            check(part["url"] in {p["url"] for p in item["passages"]}, pid)
            mode = "独立特写" if image["crop"] is None else "同图裁剪"
            check(image["file"] == f"nmc/{pid}.jpg", pid)
            check("裁剪" in image["caption"] if image["crop"] else
                  image["original"] == image["file"] and "特写" in image["caption"], pid)
            photos.append((image, part["url"], mode))
        for img, url, mode in photos:
            name = img["file"]
            path = data / name
            resource = by_file[name]
            check(img["caption"] and path.resolve().parent == data / "nmc", name)
            check(sha256(path.read_bytes()).hexdigest() == resource.digest, name)
            if pages:
                basename = Path(urlsplit(img["source"]).path).name
                check(basename in pages_by_url[url], f"{name} 未出现在关联页面")
            if resource.crop:
                digest = sha256(crop_bytes(data / "nmc" / resource.original, resource.crop)).hexdigest()
                check(digest == resource.digest, f"{name} 无法用所记原图与坐标重建")
            with Image.open(path) as im:
                im.load()
                check(im.format == "JPEG" and min(im.size) >= 64 and im.width*im.height <= 32_000_000,
                      f"{name} 格式或像素范围")
                if mode == "整体图":
                    sizes.append(max(im.size))
                else:
                    shortest = min(shortest or min(im.size), min(im.size))
            modes[mode] += 1
    return {"文物件套": len(items), "部位": len(parts), "图片": len(resources), **modes,
            "来源页": len(urls), "部位最短边像素": shortest,
            "整体长边像素范围": [min(sizes), max(sizes)], "每件部位数分布": dict(sorted(counts.items())),
            **{k: dict(Counter(a[k] for a in items)) for k in ("dynasty", "material", "category")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="核验国博档案、来源和每一张部位图")
    parser.add_argument("--pages", type=Path, help="可选，存放 <文章数字编号>.html 的本地页面快照目录")
    print(json.dumps(validate(pages=parser.parse_args().pages), indent=2, ensure_ascii=False))
