"""Evaluate independent photos without adding them to the gallery."""
import argparse
import asyncio
from hashlib import sha256
import json
from time import perf_counter
from pathlib import Path

from . import DATA, RUNTIME as ROOT_RUNTIME, CATALOG_VERSION, cloud, is_demo

from .catalog import read_catalog
from .index import Index, decide, IMAGES
from .photos import normalize

EVAL = DATA / "eval"
RUNTIME = ROOT_RUNTIME / CATALOG_VERSION


def positive_metrics(rows):
    return {
        "n": len(rows),
        "unique_artifacts": len({r["expected"] for r in rows}),
        "top1": sum(bool(r["top3"]) and r["top3"][0][0] == r["expected"] for r in rows),
        "auto_correct": sum(r["status"] == "matched" and r["expected"] in r["candidates"] for r in rows),
        "confirm": sum(r["status"] == "confirm" for r in rows),
        "unmatched": sum(r["status"] == "unmatched" for r in rows),
    }


def summarize(results, records, split):
    ok = [r for r in results if r["status"] != "error"]
    verified = [r for r in ok if not r.get("uncertain")]
    pos = [r for r in verified if r["expected"]]
    neg = [r for r in verified if not r["expected"]]
    single = {a.name for a in records.values() if len(a.images) == 1}
    groups = {
        "multiple_references": positive_metrics([r for r in pos if r["expected"] not in single]),
        "single_reference": positive_metrics([r for r in pos if r["expected"] in single]),
    }
    metrics = positive_metrics(pos)
    return {
        "records": len(records), "split": split, "total": len(results),
        "success": len(ok), "errors": len(results)-len(ok),
        "in_gallery": len(pos), "outside": len(neg), "uncertain": len(ok)-len(verified),
        "top1": metrics["top1"], "auto_correct": metrics["auto_correct"],
        "in_candidates": sum(r["expected"] in r["candidates"] for r in pos),
        "wrong_direct": sum(r["status"] == "matched" and r["expected"] not in r["candidates"]
                            for r in verified),
        "false_accept": sum(r["status"] == "matched" for r in neg),
        "outside_suggested": sum(r["status"] == "confirm" for r in neg),
        "confirm": sum(r["status"] == "confirm" for r in ok),
        "unmatched": sum(r["status"] == "unmatched" for r in ok),
        "mean_seconds": round(sum(r["seconds"] for r in ok)/len(ok), 3) if ok else None,
        "denominators": {
            "success": len(results), "errors": len(results),
            "top1": len(pos), "auto_correct": len(pos), "in_candidates": len(pos),
            "wrong_direct": len(verified), "false_accept": len(neg), "outside_suggested": len(neg),
            "confirm": len(ok), "unmatched": len(ok), "mean_seconds": len(ok),
        },
        "groups": groups,
    }


async def evaluate(split, pilot):
    if (is_demo() or pilot) and split == "blind":
        raise SystemExit("盲测请使用完整库。")
    records = read_catalog()
    if pilot:
        records = dict(list(records.items())[:10])
    idx = Index(records)
    try:
        if not idx.ready(IMAGES):
            raise SystemExit("请先完成对应规模的建库，且不要同时启动网页服务。")
        folder = EVAL / "blind" if split == "blind" else EVAL
        if not (folder / "cases.json").is_file():
            raise SystemExit("没有该分组的国博独立评测清单。")
        cases = [c for c in json.loads((folder / "cases.json").read_bytes()) if c["split"] == split]
        names = {a.name for a in records.values()}
        if is_demo() or pilot:
            cases = [c for c in cases if not c["expected"] or c["expected"] in names]
        if any(c["expected"] and c["expected"] not in names for c in cases):
            raise ValueError("评测标签与当前馆藏不符")
        if not cases:
            raise SystemExit("没有该分组的评测照片。")
        cache = RUNTIME / "eval"
        cache.mkdir(parents=True, exist_ok=True)
        path = RUNTIME / f"{'pilot' if pilot else 'demo' if is_demo() else 'full'}-{split}.json"
        reference = {sha256((DATA / i.file).read_bytes()).hexdigest()
                     for a in records.values() for i in a.images}
        results = []
        for case in cases:
            file = case["file"]
            if not file or Path(file).name != file:
                raise ValueError("无效的评测文件名")
            photo = folder / file
            if split != "blind" and not photo.is_file():
                photo = DATA.parent / "eval" / file
            raw = photo.read_bytes()
            if sha256(raw).hexdigest() in reference:
                raise ValueError(f"重复图片 {file}")
            key = sha256(f"v1:{cloud.EMBED_MODEL}:{cloud.DIMENSION}".encode() + raw).hexdigest()
            saved = cache / (key + ".json")
            start = perf_counter()
            result = {"file": file, "expected": case["expected"], "risk": case.get("risk", False),
                      "uncertain": case.get("uncertain", False)}
            try:
                if saved.exists():
                    vector, duration = json.loads(saved.read_bytes())
                else:
                    vector = await cloud.embed(image=normalize(raw))
                    duration = perf_counter() - start
                    saved.write_text(json.dumps([vector, duration]), encoding="utf-8")
                start = perf_counter()
                ranks = idx.rank(vector)
                status, choices = decide(ranks)
                result.update(top3=[(records[k].name, round(s, 4)) for k, s in ranks[:3]],
                              status=status, candidates=[records[k].name for k in choices],
                              seconds=round(duration + perf_counter() - start, 3))
            except cloud.CloudError as exc:
                result.update(status="error", error_code=exc.code, seconds=round(perf_counter() - start, 3))
            results.append(result)
            print(file, case["expected"] or "库外", result.get("top3", result.get("error_code")),
                  result["status"], flush=True)
            summary = summarize(results, records, split)
            summary["planned"] = len(cases)
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2),
                            encoding="utf-8")
            temp.replace(path)
        print(summary)
    finally:
        idx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["calibration", "test", "blind"])
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    options = parser.parse_args()
    if options.demo:
        import os
        os.environ["NMC_DEMO"] = "1"
    asyncio.run(evaluate(options.split, options.pilot))
