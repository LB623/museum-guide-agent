"""Generate the National Museum evaluation labels without altering historical ground truth."""
from argparse import ArgumentParser
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import unquote

from PIL import Image

if __package__:
    from .restore_commons import LICENSE, manifest as commons_manifest
else:
    from restore_commons import LICENSE, manifest as commons_manifest

DATA = Path(__file__).resolve().parents[1] / "data/nmc"
EVAL = DATA / "eval"
ARCHIVE = DATA.parent / "eval"

# These four may be viewed repeatedly. None can be a held-out test.
EXAMPLES = {
    "siyang-example.jpg": "四羊方尊 · 正面",
    "nmc-owl.jpg": "国博藏 · 妇好鸮尊",
    "henan-owl-2021.jpg": "河南博物院藏 · 成对器",
    "white-cup.jpg": "日用白瓷杯 · 库外",
}
CALIBRATION = {*EXAMPLES, "basin-2025.jpg", "drum-2016.jpg", "cam-bell.jpg", "henan-ding.jpg"}
REUSED = {
    "nmc-owl.jpg", "henan-owl-2021.jpg", "white-cup.jpg", "cam-bell.jpg", "henan-ding.jpg",
    "henan-owl-2008.jpg", "cam-owl.jpg", "nmc-ding.jpg", "met-cup.jpg", "ningxia-horse.jpg",
}


def read(folder, name):
    return json.loads((folder / name).read_text("utf-8"))


def hashes(folder):
    return {name: digest for digest, name in (
        line.split("  ", 1) for line in (folder / "SHA256SUMS").read_text("ascii").splitlines()
    )}


def _capture(path, credit, url):
    """Dates are provenance hints only. Keep a credit together even when dates are missing."""
    author = credit.split(" · ")[0]
    # Conservatively group two similar bylines without changing their attribution.
    if author == "Prof. Gary Lee Todd":
        author = "Gary Todd"
    with Image.open(path) as photo:
        original = photo.getexif().get_ifd(0x8769).get(36867)  # EXIF DateTimeOriginal
    date = evidence = None
    if original:
        date = datetime.strptime(original[:10], "%Y:%m:%d").date().isoformat()
        evidence = "DateTimeOriginal"
    elif match := re.search(r"/File:(20\d{6})_", unquote(url)):
        date = datetime.strptime(match[1], "%Y%m%d").date().isoformat()
        evidence = "Commons filename"
    return dict(credit_group=author, capture_date=date, date_source=evidence)


def generate():
    records = {c["id"]: c["name"] for c in read(DATA, "catalog.json")}
    seen = set(hashes(DATA).values())
    seen.update(line.split("  ", 1)[0] for line in (DATA / "commons.sha256").read_text("ascii").splitlines())
    photos = read(EVAL, "photos.json")
    earlier = [r for r in read(ARCHIVE, "cases.json") if r["file"] in REUSED]
    assert {r["file"] for r in earlier} == REUSED
    cases = {}
    for folder, rows in [(EVAL, photos), (ARCHIVE, earlier)]:
        manifest = hashes(folder)
        for row in rows:
            filename = row["file"]
            if Path(filename).name != filename or filename in cases:
                raise ValueError(f"文件名无效或重复 {filename}")
            fingerprint = sha256((folder / filename).read_bytes()).hexdigest()
            if fingerprint != manifest[filename] or fingerprint in seen:
                raise ValueError(f"文件损坏或重复使用 {filename}")
            seen.add(fingerprint)
            artifact = row.get("artifact_id")
            if filename == "nmc-owl.jpg":
                artifact = "nmc-owl"
            credit = row.get("credit") or row["description"].split("，")[0]
            if folder == ARCHIVE:
                credit += " · " + ("CC0" if "zero/" in row["license"] else "CC BY-SA " + row["license"].strip("/").split("/")[-1])
            case = {
                "file": filename, "legacy_split": "calibration" if filename in CALIBRATION else "test",
                **_capture(folder / filename, credit, row["url"]),
                "expected": records[artifact] if artifact else "",
                "credit": credit, "url": row["url"], "license": row["license"],
                "description": EXAMPLES.get(filename, row["description"]),
            }
            if filename in EXAMPLES:
                case["example"] = True
            if "owl" in filename or "ding" in filename:
                case["risk"] = True
            if filename in {"siyang-2008.jpg", "nmc-ding.jpg"}:
                case["uncertain"] = True
            cases[filename] = case
    # Never transfer a previously exposed example or calibration credit to test.
    calibration = {cases[name]["credit_group"] for name in CALIBRATION}
    for case in cases.values():
        case["split"] = "calibration" if case["credit_group"] in calibration else "test"
    return [cases[name] for name in dict.fromkeys([*EXAMPLES, *cases])]


def archive_views():
    """Keep the previous catalog's licensed photographs out of the reference and test sets."""
    gallery = {a["name"]: a for a in read(DATA.parent, "catalog.json")}
    labels = read(EVAL, "archive_regions.json")["regions"]
    regions = {r["file"]: r for r in labels}
    if len(regions) != len(labels):
        raise ValueError("旧图录局部标注含重复文件")
    checksums = {name: digest for name, _, digest in commons_manifest(DATA)}
    indexed = set(hashes(DATA).values())
    views = []
    for item in read(DATA, "catalog.json"):
        current = gallery.get(item["name"])
        for image in item["images"]:
            path = DATA / image["file"]
            digest = sha256(path.read_bytes()).hexdigest()
            if digest != checksums[path.name] or digest in indexed:
                raise ValueError(f"旧图录实拍损坏或已入参考库 {path.name}")
            label = regions.pop(path.name, None)
            if label:
                parts = {p["id"]: p["name"] for p in current["parts"]} if current else {}
                if parts.get(label["part_id"]) != label["name"]:
                    raise ValueError(f"旧图录部位不属于对应藏品 {path.name}")
                if label["crop"] is not None:
                    left, top, right, bottom = label["crop"]
                    with Image.open(path) as photo:
                        if not (0 <= left < right <= photo.width and 0 <= top < bottom <= photo.height
                                and min(right-left, bottom-top) >= 64):
                            raise ValueError(f"旧图录裁剪框无效 {path.name}")
            views.append(dict(file=image["file"], expected=current["id"] if current else None,
                              source_sha256=digest, source=image["source"], credit=image["credit"],
                              license=image["license"], label=label,
                              **_capture(path, image["credit"], image["source"])))
    if regions:
        raise ValueError(f"旧图录标注缺少底图 {list(regions)}")
    return views


def other_museum(cases, archive):
    """Replay remaining Henan photos as external probes, never as a new NMC blind set."""
    # The supplement records the licenses in its credit line and README.
    licenses = {
        "CC0 1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
        "CC BY 3.0": "https://creativecommons.org/licenses/by/3.0/",
        "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    }
    reused = hashes(ARCHIVE)
    seen = set(hashes(DATA).values()) | set(hashes(EVAL).values())
    seen.update(reused[name] for name in REUSED)
    seen.update(row["source_sha256"] for row in archive)
    sources = [c["url"] for c in cases] + [a["source"] for a in archive]
    views = []
    for folder in (ARCHIVE, ARCHIVE / "blind", ARCHIVE / "supplement"):
        checksums = hashes(folder)
        supplement = folder.name == "supplement"
        for row in read(folder, "images.json" if supplement else "cases.json"):
            name = row["file"]
            if folder == ARCHIVE and name in REUSED:
                continue
            if Path(name).name != name:
                raise ValueError(f"无效的外馆实拍文件名 {name}")
            path = folder / name
            digest = sha256(path.read_bytes()).hexdigest()
            if digest != checksums[name] or digest in seen:
                raise ValueError(f"外馆实拍损坏或重复 {name}")
            seen.add(digest)
            if supplement:
                source, credit = row["source"], row["credit"]
                license_url = licenses[credit.split(" · ")[-1]]
            else:
                source, credit = row["url"], row["description"].split("，")[0]
                license_url = row["license"]
            if not source or not credit or not LICENSE.fullmatch(license_url):
                raise ValueError(f"缺少外馆实拍署名或许可 {name}")
            sources.append(source)
            views.append(dict(file=path.relative_to(ARCHIVE).as_posix(), source_sha256=digest,
                              source=source, credit=credit, license=license_url,
                              uncertain=row.get("uncertain", False), **_capture(path, credit, source)))
    if len({unquote(url).replace(" ", "_") for url in sources}) != len(sources):
        raise ValueError("实拍来源重复，请核对原文件和缩略图是否来自同一张照片。")
    return views


if __name__ == "__main__":
    parser = ArgumentParser(description="核对国博识图评测照片、分组、标签和校验值")
    parser.add_argument("--write", action="store_true", help="根据当前图录重新生成国博评测清单")
    generated = generate()
    views = archive_views()
    external = other_museum(generated, views)
    if parser.parse_args().write:
        (EVAL / "cases.json").write_text(json.dumps(generated, indent=2, ensure_ascii=False) + "\n", "utf-8")
    if generated != read(EVAL, "cases.json"):
        raise SystemExit("国博评测标签有变化，请核实后再加 --write 重新生成。")
    test_count = sum(c["split"] == "test" for c in generated)
    print(f"国博评测清单通过 · {len(generated)} 张实拍 · 按署名隔离后留出 {test_count} 张 · {len(EXAMPLES)} 张同时供演示")
    print(f"旧图录单列 · {len(views)} 张实拍 · {sum(bool(v['label']) for v in views)} 处部位初标")
    print(f"历史外馆单列 · {len(external)} 张实拍 · 含 {sum(v['uncertain'] for v in external)} 张待核")
