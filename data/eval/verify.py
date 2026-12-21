"""Offline integrity and leakage checks for the independent photographs."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent


def fingerprint(path: Path) -> tuple[str, bytes]:
    with Image.open(path) as photo:
        # A quick screen for differently sized copies, not an identity classifier.
        gray = ImageOps.exif_transpose(photo).convert("L")
        preview = gray.resize((32, 32), Image.Resampling.LANCZOS).tobytes()
    return sha256(path.read_bytes()).hexdigest(), preview


def digests(directory: Path) -> dict[str, str]:
    return {
        name: digest for digest, name in (
            entry.split("  ", 1)
            for entry in (directory / "SHA256SUMS").read_text("ascii").splitlines()
        )
    }


def main() -> None:
    cases = json.loads((ROOT / "cases.json").read_text("utf-8"))
    catalog = json.loads((ROOT.parent / "catalog.json").read_text("utf-8"))
    known = {item["name"] for item in catalog}
    records = {
        image["file"]: fingerprint(ROOT.parent / image["file"])
        for item in catalog for image in item["images"]
    }
    expected_digests = digests(ROOT)
    blind = ROOT / "blind"
    if (blind / "cases.json").is_file():
        for row in json.loads((blind / "cases.json").read_bytes()):
            if row["split"] != "blind" or Path(row["file"]).name != row["file"]:
                raise ValueError("盲测清单分组或路径错误")
            cases.append({**row, "file": "blind/" + row["file"]})
        expected_digests.update({"blind/" + name: digest for name, digest in digests(blind).items()})
    counts = Counter()
    errors = []
    extra = ROOT / "supplement"
    if (extra / "images.json").exists():
        extras = json.loads((extra / "images.json").read_text("utf-8"))
        extra_digests = digests(extra)
        ids = {item["id"] for item in catalog}
        for entry in extras:
            name = entry["file"]
            if entry["id"] not in ids or not entry["source"] or not entry["credit"]:
                errors.append(f"{name}: invalid reference or missing credit")
            digest, preview = fingerprint(extra / name)
            if extra_digests.pop(name, None) != digest:
                errors.append(f"{name}: reference file changed or duplicated")
            if not any(digest == record[0] for record in records.values()):
                records[f"supplement/{name}"] = (digest, preview)
        if extra_digests:
            errors.append(f"unlisted reference files: {list(extra_digests)}")
    for case in cases:
        name = case["file"]
        label = case["expected"]
        split = case["split"]
        if split not in {"calibration", "test", "blind"} or (label and label not in known):
            errors.append(f"{name}: invalid split or unknown label {split} {label}")
        if case["risk"] and (label or split != "test"):
            errors.append(f"{name}: external lookalike must stay in test")
        if not case["description"] or not case["url"] or not case["license"]:
            errors.append(f"{name}: missing attribution")
        digest, preview = fingerprint(ROOT / name)
        if expected_digests.pop(name, None) != digest:
            errors.append(f"{name}: file changed or duplicated")
        for other, (digest_other, preview_other) in records.items():
            error = sum(abs(x-y) for x, y in zip(preview, preview_other)) / len(preview)
            if digest == digest_other or error < 3:
                errors.append(f"{name} / {other}: review potential duplicate")
        records[name] = (digest, preview)
        kind = "in" if label else "out"
        counts[split, "uncertain" if case.get("uncertain") else kind] += 1
    if expected_digests:
        errors.append(f"unlisted files: {list(expected_digests)}")
    if errors:
        raise SystemExit("\n".join(errors))
    for (split, kind), count in sorted(counts.items()):
        print(f"{split} {kind} = {count}")
    print(f"Verified {len(cases)} photos against {len(records) - len(cases)} reference files, including supplements.")


if __name__ == "__main__":
    main()
