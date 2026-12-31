"""Offline end-to-end recognition report. Uses the same ASGI routes as the gallery."""
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from itertools import count
import json
from time import perf_counter

import httpx
from PIL import Image

from scripts.nmc_cases import archive_views, generate, other_museum

from . import DATA, catalog_runtime, is_demo, rankings
from .evaluate import transformed


def read_answer(chunks):
    """Parse the app's SSE packets at the time their last byte was sent by ASGI."""
    buffer, text = b"", []
    first = done = None
    for elapsed, body in chunks:
        buffer += body
        while b"\n\n" in buffer:
            block, buffer = buffer.split(b"\n\n", 1)
            event, payload = block.decode().split("\ndata: ", 1)
            data = json.loads(payload)
            if done is not None:
                raise ValueError("done 后仍有讲解事件")
            if event == "event: delta":
                if data["text"] and first is None:
                    first = elapsed
                text.append(data["text"])
            elif event == "event: done":
                done = elapsed
                if not data.get("passages") or not data.get("sources"):
                    raise ValueError("离线讲解缺少依据")
            else:
                raise ValueError(f"离线讲解异常 {event}")
    if buffer or done is None or first is None:
        raise ValueError("离线讲解缺少完整的 delta 或 done")
    return dict(text="".join(text), first_delta_ms=first, done_ms=done,
                passages=data["passages"], sources=data["sources"])


async def _diagnose(token, expected):
    from .main import app

    # httpx's ASGI transport buffers the whole response. Timestamp the real
    # sends instead of treating client-side iteration as a streaming clock.
    chunks = []

    async def timed(scope, receive, send):
        async def capture(message):
            if message.get("body"):
                chunks.append(((perf_counter() - start) * 1000, message["body"]))
            await send(message)
        await app(scope, receive, capture)

    question = "这里有什么特点？"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=timed), base_url="http://testserver") as client:
        start = perf_counter()
        result = await client.post("/api/chat", json={
            "id": token, "artifact_id": expected, "question": question, "chat_mode": "local", "use_photo": False})
        elapsed = (perf_counter() - start) * 1000
    result.raise_for_status()
    return dict(question=question, chat_mode="local", elapsed_ms=elapsed, **read_answer(chunks))


async def _check(client, content, name, group, expected, part=None):
    stages = {}
    context = rankings.capture.set(stages)
    try:
        response = await client.post("/api/recognitions", data={"allow_cloud": "false"},
                                     files={"file": (name, content, "image/jpeg")})
    finally:
        rankings.capture.reset(context)
    result = response.raise_for_status().json()
    token, status = result["id"], result["status"]
    candidates = {c["id"]: (c["part"] or {}).get("id") for c in result["candidates"]}
    # Field and archive photos measure object reachability. Score labeled details separately.
    target = group != "uncertain" and expected in candidates
    if group in ("reference", "transformed"):
        target = target and candidates[expected] == part
    focus = candidates.get(expected)
    choice = answer = None
    reachable = None if group == "uncertain" else False
    try:
        if status == "confirm" and target:
            choice = {"artifact_id": expected, "part_id": part if focus == part else None}
            confirmed = await client.post(f"/api/recognitions/{token}/confirm", json=choice)
            reachable = confirmed.raise_for_status().json() == {"id": token, **choice}
        elif status == "matched" and group != "uncertain":
            reachable = bool(token) and target and len(candidates) == 1
        if reachable:
            answer = await _diagnose(token, expected)
    finally:
        if token:
            (await client.delete("/api/visits/" + token)).raise_for_status()
    return dict(group=group, file=name, expected=expected, part=part, status=status,
                engine=result["engine"], adjudicated=result["adjudicated"], notice=result["notice"],
                raw_rankings=stages, displayed_candidates=result["candidates"],
                candidates=candidates, reachable=reachable,
                query_sha256=sha256(content).hexdigest(), choice=choice, answer=answer,
                confirmed=bool(choice and reachable))


async def audit(client, records, *, include_transforms=True):
    """Simulate a visitor who can select the correct candidate, never confirm a negative."""
    rows = []
    cases = generate()
    if cases != json.loads((DATA / "nmc/eval/cases.json").read_bytes()):
        raise ValueError("评测清单与实拍来源不一致，请运行 scripts/nmc_cases.py 核对。")
    archive = archive_views()
    external = other_museum(cases, archive)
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
    for case in cases:
        path = folder / case["file"]
        if not path.is_file():
            path = DATA / "eval" / case["file"]
        expected = gallery.get(case["expected"])
        group = "uncertain" if case.get("uncertain") else ("field" if expected else "outside")
        content = path.read_bytes()
        row = await _check(client, content, path.name, group, expected)
        rows.append(dict(row, split=case["split"], legacy_split=case["legacy_split"],
                         credit_group=case["credit_group"], capture_date=case["capture_date"],
                         date_source=case["date_source"], uncertain=case.get("uncertain", False),
                         source_sha256=sha256(content).hexdigest(), source=case["url"],
                         credit=case["credit"], license=case["license"]))

    # Preserve the original denominators. Never pool old reference photos or
    # crops of those same photos into the current calibration/test cohorts.
    summary = _summary(rows)
    for view in archive:
        path = DATA / "nmc" / view["file"]
        expected, label = view["expected"], view["label"]
        group = "field" if expected else "outside"
        part = label["part_id"] if label else None
        crop = label["crop"] if label else None
        source = {k: view[k] for k in ("source_sha256", "source", "credit", "license",
                                      "credit_group", "capture_date", "date_source")}
        row = await _check(client, path.read_bytes(), path.name, group, expected, None if crop else part)
        rows.append(dict(row, split="archive", **source))
        if crop:
            stream = BytesIO()
            with Image.open(path) as image:
                image.crop(crop).convert("RGB").save(stream, "JPEG", quality=90)
            row = await _check(client, stream.getvalue(), path.name, "crop", expected, part)
            rows.append(dict(row, split="archive", crop=crop, **source))
    for view in external:
        path = DATA / "eval" / view["file"]
        group = "uncertain" if view["uncertain"] else "outside"
        row = await _check(client, path.read_bytes(), path.name, group, None)
        rows.append({**row, **view, "split": "other_museum"})
    splits = {key: _summary([r for r in rows if r.get("split") == key])
              for key in ("calibration", "test", "archive", "other_museum")}
    legacy = {key: _summary([r for r in rows if r.get("legacy_split") == key])
              for key in ("calibration", "test")}
    return {"summary": summary, "splits": splits, "legacy_splits": legacy, "cases": rows}


def _correct_match(row):
    return row["reachable"] and list(row["candidates"]) == [row["expected"]]


def _summary(rows):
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
            labeled = [r for r in cases if r["part"]]
            proposed = [r for r in labeled if r["candidates"].get(r["expected"])]
            wrong = [r for r in proposed if r["candidates"][r["expected"]] != r["part"]]
            summary[group].update(
                direct=sum(r["status"] == "matched" and _correct_match(r) for r in cases),
                wrong_direct=sum(r["status"] == "matched" and not _correct_match(r) for r in cases),
                reachable=sum(r["reachable"] for r in cases),
                object_top1=sum(bool(r["candidates"]) and next(iter(r["candidates"])) == r["expected"] for r in cases),
                object_hits=sum(r["expected"] in r["candidates"] for r in cases),
                part_labels=len(labeled), part_proposed=len(proposed),
                part_correct=len(proposed) - len(wrong), wrong_part_candidate=len(wrong),
                wrong_part_direct=sum(r["status"] == "matched" for r in wrong),
            )
    return summary


def validate_recognition(rows):
    """Check the original suggestions, even if the visitor confirmed only the object."""
    failures = []
    for row in rows:
        if row["group"] == "uncertain":
            continue
        focus = row["candidates"].get(row["expected"])
        if (row["part"] and focus and focus != row["part"]) or (
                row["status"] == "matched" and not _correct_match(row)):
            failures.append(f'{row["group"]}/{row["file"]} {row["candidates"]}')
    if failures:
        raise ValueError("错误直达或部位候选：" + "，".join(failures))


def save_report(report, directory):
    folder = directory / "acceptance"
    folder.mkdir(exist_ok=True, parents=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    for index in count():
        batch = stamp if index == 0 else f"{stamp}_{index:03d}"
        path = folder / f"{batch}.json"
        try:
            output = path.open("x", encoding="utf-8")
        except FileExistsError:
            continue
        with output:
            json.dump({"batch": batch, **report}, output, ensure_ascii=False, indent=2)
        return path


async def run():
    from .main import app
    if is_demo():
        raise SystemExit("请使用完整馆藏运行离线接口验收。")
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        report = await audit(client, app.state.records)
        report["local_semantic"] = app.state.local.semantic is not None
    path = save_report(report, catalog_runtime())
    print(report["summary"], report["splits"], path)
    validate_recognition(report["cases"])
    return path


if __name__ == "__main__":
    asyncio.run(run())
