"""Generate the National Museum evaluation labels without altering historical ground truth."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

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
                "file": filename, "split": "calibration" if filename in CALIBRATION else "test",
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
    return [cases[name] for name in dict.fromkeys([*EXAMPLES, *cases])]


if __name__ == "__main__":
    parser = ArgumentParser(description="核对国博识图评测照片、分组、标签和校验值")
    parser.add_argument("--write", action="store_true", help="根据当前图录重新生成国博评测清单")
    generated = generate()
    if parser.parse_args().write:
        (EVAL / "cases.json").write_text(json.dumps(generated, indent=2, ensure_ascii=False) + "\n", "utf-8")
    if generated != read(EVAL, "cases.json"):
        raise SystemExit("国博评测标签有变化，请核实后再加 --write 重新生成。")
    print(f"国博评测清单通过 · {len(generated)} 张独立实拍 · {len(EXAMPLES)} 张同时供演示")
