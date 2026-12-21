"""Evaluate independent photos without adding them to the gallery."""
import argparse
import asyncio
from hashlib import sha256
import json
from time import perf_counter

from . import DATA, RUNTIME, cloud
from .catalog import read_catalog
from .index import Index, decide, IMAGES
from .photos import normalize

EVAL = DATA / "eval"


async def evaluate(split, pilot):
    records = read_catalog()
    if pilot:
        records = dict(list(records.items())[:10])
    idx = Index(records)
    try:
        if not idx.ready(IMAGES):
            raise SystemExit("请先完成对应规模的建库，且不要同时启动网页服务。")
        cases = json.loads((EVAL / "cases.json").read_text(encoding="utf-8"))
        cache = RUNTIME / "eval"
        cache.mkdir(exist_ok=True)
        reference = {sha256((DATA / i.file).read_bytes()).hexdigest()
                     for a in records.values() for i in a.images}
        results = []
        for case in cases:
            if case["split"] != split:
                continue
            file = case["file"]
            raw = (EVAL / file).read_bytes()
            if sha256(raw).hexdigest() in reference:
                raise ValueError(f"重复图片 {file}")
            key = sha256(f"v1:{cloud.EMBED_MODEL}:{cloud.DIMENSION}".encode() + raw).hexdigest()
            saved = cache / (key + ".json")
            start = perf_counter()
            if not saved.exists():
                vector = await cloud.embed(image=normalize(raw))
                saved.write_text(json.dumps([vector, perf_counter() - start]))
            vector, duration = json.loads(saved.read_text())
            start = perf_counter()
            ranks = idx.rank(vector)
            status, choices = decide(ranks)
            latency = duration + perf_counter() - start
            result = {"file": file, "expected": case["expected"], "risk": case.get("risk", False),
                      "uncertain": case.get("uncertain", False),
                      "top3": [(records[k].name, round(s, 4)) for k, s in ranks[:3]], "status": status,
                      "candidates": [records[k].name for k in choices], "seconds": round(latency, 3)}
            results.append(result)
            print(file, case["expected"] or "库外", result["top3"], status, flush=True)
        pos = [r for r in results if r["expected"] and not r["uncertain"]]
        neg = [r for r in results if not r["expected"]]
        summary = {"records": len(records), "split": split, "total": len(results),
                   "in_gallery": len(pos), "outside": len(neg), "uncertain": len(results)-len(pos)-len(neg),
                   "top1": sum(r["top3"][0][0] == r["expected"] for r in pos),
                   "in_candidates": sum(r["expected"] in r["candidates"] for r in pos),
                   "wrong_direct": sum(r["status"] == "matched" and r["expected"] not in r["candidates"] for r in results),
                   "false_accept": sum(r["status"] == "matched" for r in neg),
                   "outside_suggested": sum(r["status"] == "confirm" for r in neg),
                   "confirm": sum(r["status"] == "confirm" for r in results),
                   "mean_seconds": round(sum(r["seconds"] for r in results)/max(len(results), 1), 3)}
        print(summary)
        path = RUNTIME / f"{'pilot' if pilot else 'full'}-{split}.json"
        path.write_text(json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    finally:
        idx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["calibration", "test"])
    parser.add_argument("--pilot", action="store_true")
    options = parser.parse_args()
    asyncio.run(evaluate(options.split, options.pilot))
