"""The evaluator must report outages separately from ranking failures."""
from types import SimpleNamespace
import asyncio
import json

import pytest

from backend import evaluate as ev


@pytest.mark.parametrize("pilot", [True, False])
def test_blind_requires_the_full_gallery(monkeypatch, pilot):
    monkeypatch.setenv("NMC_DEMO", "0" if pilot else "1")
    with pytest.raises(SystemExit, match="完整库"):
        asyncio.run(ev.evaluate("blind", pilot))


def test_one_timeout_does_not_abort_or_change_metric_denominators(tmp_path, monkeypatch):
    cases_dir = tmp_path / "eval" / "blind"
    cases_dir.mkdir(parents=True)
    cases = [{"file": f"{i}.jpg", "split": "blind", "expected": label}
             for i, label in enumerate(["甲", "甲", "", "乙", ""])]
    (cases_dir / "cases.json").write_text(json.dumps(cases))
    for i, case in enumerate(cases):
        (cases_dir / case["file"]).write_bytes(str(i).encode())
    image = SimpleNamespace(file="nmc/a.jpg")
    supplement = SimpleNamespace(file="nmc/b.jpg")
    for row in [image, supplement]:
        (tmp_path / row.file).parent.mkdir(exist_ok=True, parents=True)
        (tmp_path / row.file).write_bytes(b"reference")
    records = {"a": SimpleNamespace(images=[image], parts=[], name="甲"),
               "b": SimpleNamespace(images=[image, supplement], parts=[], name="乙")}
    closed = []

    async def embed(*, image):
        if image == b"0":
            raise ev.cloud.CloudError("embedding_timeout", "timeout")
        # A checkpoint already exists even if a later request crashes.
        report = json.loads((tmp_path / "runtime/full-blind.json").read_bytes())
        assert len(report["cases"]) == int(image)
        return [int(image)]

    class FakeIndex:
        def __init__(self, data):
            assert data == records

        def ready(self, collection):
            return True

        def rank(self, vector):
            return {1: [("a", .99)], 2: [("b", .01)], 3: [("b", .8)], 4: [("b", .9)]}[vector[0]]

        def close(self):
            closed.append(True)

    monkeypatch.setattr(ev, "EVAL", cases_dir.parent)
    monkeypatch.setattr(ev, "DATA", tmp_path)
    monkeypatch.setattr(ev, "RUNTIME", tmp_path / "runtime")
    monkeypatch.setattr(ev, "normalize", lambda raw: raw)
    monkeypatch.setattr(ev, "read_catalog", lambda: records)
    monkeypatch.setattr(ev, "Index", FakeIndex)
    monkeypatch.setattr(ev.cloud, "embed", embed)
    monkeypatch.setenv("MATCH_FLOOR", "0.74")
    monkeypatch.setenv("MATCH_DIRECT", "0.86")
    asyncio.run(ev.evaluate("blind", False))
    data = json.loads((tmp_path / "runtime/full-blind.json").read_bytes())
    assert closed == [True]
    first = data["cases"][0]
    assert first["file"] == "0.jpg" and first["status"] == "error"
    assert first["error_code"] == "embedding_timeout"
    s = data["summary"]
    assert s["total"] == 5 and s["success"] == 4 and s["errors"] == 1
    assert s["unmatched"] == 1 and s["false_accept"] == 1
    assert s["denominators"]["top1"] == 2 and s["denominators"]["confirm"] == 4
    assert s["denominators"]["false_accept"] == 2
    assert s["groups"]["multiple_references"]["confirm"] == 1
    assert s["groups"]["single_reference"]["auto_correct"] == 1
    assert s["groups"]["single_reference"]["top1"] == 1


def test_all_failures_have_no_success_denominator():
    rows = [{"file": "timeout.jpg", "status": "error", "expected": ""}]
    report = ev.summarize(rows, {}, "test")
    assert report["success"] == report["unmatched"] == report["outside"] == 0
    assert report["errors"] == 1 and report["mean_seconds"] is None
