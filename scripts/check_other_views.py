"""Replay the local recognizer against extra views and hand-labelled regions.

No network calls. Pair each test image with the report by SHA-256, keeping
them out of the reference library. The extra crops are applied in memory.
"""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import DATA, catalog_runtime
from backend.catalog import read_catalog
from backend.local import LocalIndex
from backend.photos import normalize

# filename, expected part suffix, box in pixels in the secondary image
REGIONS = [
    ("c1.jpg", 1, (85, 0, 550, 182)),
    ("c6.jpg", 2, (80, 640, 1040, 1500)),
    ("c11.jpg", 3, (0, 170, 730, 1260)),
    ("news3.jpg", 5, (256, 230, 540, 339)),
    ("c2.jpg", 1, (232, 31, 548, 374)),
    ("c2.jpg", 5, (175, 568, 419, 966)),
    ("b1.jpg", 1, (39, 110, 449, 443)),
    ("b1.jpg", 4, (170, 508, 870, 943)),
    ("e2.jpg", 3, (243, 162, 828, 475)),
    ("e2.jpg", 4, (280, 407, 456, 567)),
    ("wenwu21-1.jpg", 1, (320, 80, 745, 545)),
    ("wenwu21-1.jpg", 5, (75, 680, 440, 1090)),
    ("i2.jpg", 1, (101, 204, 428, 831)),
    ("i2.jpg", 5, (115, 846, 880, 1426)),
    ("nmc-owl.jpg", 5, (120, 750, 928, 1350)),
]


def main():
    parser = argparse.ArgumentParser(description="复测未入库照片及其局部，不调用云服务。")
    parser.add_argument("folders", nargs="*", type=Path, help="按报告文件名保存的原始测试图片目录")
    args = parser.parse_args()
    folders = args.folders or [ROOT / ".qa" / name for name in ("angles", "nmc", "independent")]
    folders += [DATA / "eval", DATA / "eval" / "blind"]
    manifest = json.loads((ROOT / "docs/库外与异图测试.json").read_bytes())
    sources = {row["file"]: row for row in manifest["cases"] if row.get("sha256")}
    records = read_catalog()
    if len(records) != manifest["total"]:
        raise SystemExit("请使用完整国博图集。")
    index = LocalIndex(records, legacy_evaluation=True)
    if not index.semantic:
        raise SystemExit("复现历史离线评测需要 DINOv2，请先运行 python -m backend.semantic。")
    known = {sha256((DATA / ref.file).read_bytes()).hexdigest() for ref in index.refs}
    photos = {}
    for name, row in sources.items():
        if Path(name).name != name or row["sha256"] in known:
            raise ValueError(name)
        for folder in folders:
            path = folder / name
            if path.is_file() and sha256(path.read_bytes()).hexdigest() == row["sha256"]:
                photos[name] = path
                known.add(row["sha256"])
                break
        else:
            raise SystemExit(f"缺少相符的测试图 {name}，请参照报告提供原图。")

    def run(name, raw, part=None, box=None):
        expected = sources[name]["expected"]
        hit = index.recognize(normalize(raw))
        return dict(file=name, expected=expected, expected_part=part, box=box,
                    status=hit.status, choices=hit.keys, parts=hit.parts,
                    correct_object=expected in hit.keys if expected else None,
                    correct_part=hit.parts.get(expected) == part if part else None)

    full = [run(name, path.read_bytes()) for name, path in photos.items()]
    details = []
    for name, suffix, box in REGIONS:
        key = sources[name]["expected"]
        part = f"{key}-{suffix:02d}"
        assert records[key].part(part)
        stream = BytesIO()
        with Image.open(photos[name]) as image:
            assert 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height
            image.crop(box).convert("RGB").save(stream, "JPEG", quality=90)
        details.append(run(name, stream.getvalue(), part, box))
    positive = [row for row in full if row["expected"]]
    negative = [row for row in full if not row["expected"]]
    summary = dict(full_in=len(positive), full_hit=sum(r["correct_object"] for r in positive),
                   outside=len(negative), outside_matched=sum(r["status"] == "matched" for r in negative),
                   outside_suggested=sum(r["status"] == "confirm" for r in negative),
                   details=len(details), object_hit=sum(r["correct_object"] for r in details),
                   part_hit=sum(r["correct_part"] for r in details),
                   wrong_part=sum(any(r["parts"].values()) and not r["correct_part"] for r in details),
                   rejected=sum(r["status"] == "unmatched" for r in details))
    report = dict(note="异图局部取自库外与异图测试中同名照片。坐标左上含、右下不含。命中含待确认候选。",
                  semantic=bool(index.semantic), summary=summary, details=details, originals=full)
    out = catalog_runtime() / "other_views.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(summary, out)


if __name__ == "__main__":
    main()
