"""Offline end-to-end recognition report. Uses the same ASGI routes as the gallery."""
import asyncio
import json

import httpx
from PIL import Image

from . import DATA, catalog_runtime, is_demo
from .evaluate import transformed


async def _check(client, content, name, group, expected, part=None):
    response = await client.post("/api/recognitions", data={"allow_cloud": "false"},
                                 files={"file": (name, content, "image/jpeg")})
    result = response.raise_for_status().json()
    token, status = result["id"], result["status"]
    candidates = {c["id"]: (c["part"] or {}).get("id") for c in result["candidates"]}
    # Field photos have an object label only. For reference images require exact focus.
    target = group != "uncertain" and expected in candidates and (group == "field" or candidates[expected] == part)
    reachable = None if group == "uncertain" else False
    try:
        if status == "confirm" and target:
            choice = {"artifact_id": expected, "part_id": part}
            confirmed = await client.post(f"/api/recognitions/{token}/confirm", json=choice)
            reachable = confirmed.raise_for_status().json() == {"id": token, **choice}
        elif status == "matched" and group != "uncertain":
            reachable = bool(token) and target and len(candidates) == 1
    finally:
        if token:
            (await client.delete("/api/visits/" + token)).raise_for_status()
    return dict(group=group, file=name, expected=expected, part=part, status=status,
                candidates=candidates, reachable=reachable)


async def audit(client, records, *, include_transforms=True):
    """Simulate a visitor who can select the correct candidate, never confirm a negative."""
    rows = []
    for item in records.values():
        for ref in [*item.images, *item.parts]:
            path = DATA / ref.file
            part = ref.id if hasattr(ref, "crop") else None
            rows.append(await _check(client, path.read_bytes(), path.name, "reference", item.id, part))
            if include_transforms:
                with Image.open(path) as image:
                    query = transformed(image)
                rows.append(await _check(client, query, path.name, "transformed", item.id, part))

    gallery = {a.name: a.id for a in records.values()}
    folder = DATA / "nmc/eval"
    for case in json.loads((folder / "cases.json").read_bytes()):
        path = folder / case["file"]
        if not path.is_file():
            path = DATA / "eval" / case["file"]
        expected = gallery.get(case["expected"])
        group = "uncertain" if case.get("uncertain") else ("field" if expected else "outside")
        row = await _check(client, path.read_bytes(), path.name, group, expected)
        rows.append(dict(row, split=case["split"], uncertain=case.get("uncertain", False)))

    summary = {}
    for group in sorted({row["group"] for row in rows}):
        cases = [row for row in rows if row["group"] == group]
        summary[group] = dict(
            total=len(cases),
            confirm=sum(r["status"] == "confirm" for r in cases),
            unmatched=sum(r["status"] == "unmatched" for r in cases),
        )
        if group == "uncertain":
            summary[group]["matched"] = sum(r["status"] == "matched" for r in cases)
        else:
            summary[group].update(
                direct=sum(r["status"] == "matched" and r["reachable"] for r in cases),
                wrong_direct=sum(r["status"] == "matched" and not r["reachable"] for r in cases),
                reachable=sum(r["reachable"] for r in cases),
            )
    return {"summary": summary, "cases": rows}


async def run():
    from .main import app
    if is_demo():
        raise SystemExit("请使用完整馆藏运行离线接口验收。")
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        report = await audit(client, app.state.records)
        report["local_semantic"] = app.state.local.semantic is not None
    path = catalog_runtime() / "acceptance.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf8")
    print(report["summary"], path)


if __name__ == "__main__":
    asyncio.run(run())
