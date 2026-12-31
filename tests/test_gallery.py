"""Check the delivered gallery offline without ever opening the live Qdrant files."""
from io import BytesIO
import json
import os
import socket
from types import SimpleNamespace

import cv2
import httpx
import numpy as np
from PIL import Image
import pytest
from starlette.datastructures import State

from backend import DATA, ROOT, main, catalog, semantic, acceptance, rankings
from backend.index import decide
from backend.evaluate import transformed
from backend.guide import packet
from backend.local import LocalIndex
from scripts import nmc_cases


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("centered", [[.68, .61], [.56, .82]])
async def test_rejected_first_choice_keeps_both_raw_rankings(monkeypatch, centered):
    # Either the gap stays too small or the cropped view changes the leader.
    model = semantic.SemanticIndex.__new__(semantic.SemanticIndex)
    model.refs = [SimpleNamespace(artifact_id=k, id=k + "-photo") for k in ("a", "b")]
    model.vectors = np.eye(2)
    calls = []

    def feature(photo, *, center=False):
        calls.append(center)
        return np.array(centered if center else [.66, .60])

    model.feature = feature
    local = LocalIndex.__new__(LocalIndex)
    local.semantic, local.legacy_evaluation = model, False
    state = State({"index": None, "local": SimpleNamespace(recognize=local._suggest)})
    monkeypatch.setattr(main.app, "state", state)
    photo = (DATA / "nmc/eval/siyang-example.jpg").read_bytes()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://testserver") as client:
        row = await acceptance._check(client, photo, "query.jpg", "field", "a")
    assert rankings.capture.get() is None
    assert calls == [False, True]
    assert row["status"] == "unmatched" and not row["candidates"] and not row["choice"]
    assert row["raw_rankings"]["dinov2_full"][0] == {"artifact_id": "a", "ref_id": "a-photo", "score": .66}
    retry = row["raw_rankings"]["dinov2_center"]
    assert [r["score"] for r in retry] == sorted(centered, reverse=True)
    assert retry[0]["artifact_id"] == ("a" if centered[0] > centered[1] else "b")
    assert row["displayed_candidates"] == [] and not row["confirmed"]


@pytest.mark.parametrize("status", ["confirm", "matched"])
def test_wrong_owl_focus_blocks_release_even_after_confirming_whole(status):
    # The old gate accepted this wrong suggestion once the whole object was selected.
    owl, claws = "nmc-250872", "nmc-250872-06"
    row = dict(group="crop", file="nmc-owl.jpg", expected=owl, part=claws, status=status,
               reachable=True, candidates={owl: claws})
    row["candidates"][owl] = "nmc-250872-04"
    stats = acceptance._summary([row])["crop"]
    assert stats["wrong_direct"] == 0 and stats["part_correct"] == 0
    assert stats["wrong_part_candidate"] == 1
    with pytest.raises(ValueError, match="nmc-owl.jpg"):
        acceptance.validate_recognition([row])
    row["candidates"][owl] = None
    acceptance.validate_recognition([row])
    row["candidates"][owl] = claws
    acceptance.validate_recognition([row])


@pytest.mark.parametrize("reachable", [False, True])
def test_failed_match_on_transformed_photo_blocks_release(reachable):
    row = dict(group="transformed", file="transformed.jpg", expected="a", part=None,
               status="matched", candidates={"b": None}, reachable=reachable)
    with pytest.raises(ValueError, match="transformed.jpg"):
        acceptance.validate_recognition([row])


def test_capture_groups_exclude_shared_authors_and_preserve_prior_splits():
    cases = nmc_cases.generate()
    by_name = {c["file"]: c for c in cases}
    for a, b in [("basin-2025.jpg", "houmuwu-2025.jpg"), ("henan-ding.jpg", "ningxia-horse.jpg")]:
        assert by_name[a]["split"] == by_name[b]["split"] == "calibration"
        assert by_name[a]["legacy_split"] != by_name[b]["legacy_split"]
        assert by_name[a]["capture_date"] == by_name[b]["capture_date"]
    assert by_name["henan-ding.jpg"]["date_source"] == "DateTimeOriginal"
    assert by_name["houmuwu-2025.jpg"]["date_source"] == "Commons filename"
    assert by_name["dayu-2011.jpg"]["capture_date"] is None
    calibration = {c["credit_group"] for c in cases if c["split"] == "calibration"}
    test = {c["credit_group"] for c in cases if c["split"] == "test"}
    assert not calibration & test
    assert sum(c["split"] == "test" for c in cases) == 6
    assert sum(c["legacy_split"] == "test" for c in cases) == 13


def test_report_replays_do_not_overwrite_prior_run(tmp_path, monkeypatch):
    instant = acceptance.datetime.now(acceptance.timezone.utc)
    monkeypatch.setattr(acceptance, "datetime", SimpleNamespace(now=lambda tz: instant))
    path = tmp_path / "acceptance.json"
    path.write_bytes(b"previous")
    first = acceptance.save_report({"cases": []}, tmp_path)
    original = first.read_bytes()
    second = acceptance.save_report({"cases": [{}]}, tmp_path)
    assert first != second and first.read_bytes() == original != second.read_bytes()
    for report, cases in ((first, []), (second, [{}])):
        assert json.loads(report.read_bytes()) == {"batch": report.stem, "cases": cases}
    assert path.read_bytes() == b"previous"


def test_offline_replay_needs_evidence_and_terminal_event():
    delta = packet("delta", text="示例").encode()
    chunks = [(1.0, delta[:20]), (2.0, delta[20:])]
    with pytest.raises(ValueError, match="done"):
        acceptance.read_answer(chunks)
    with pytest.raises(ValueError, match="依据"):
        acceptance.read_answer(chunks + [(4.0, packet("done", passages=[], sources=[]).encode())])
    refs = dict(sources=[{"url": "u"}], passages=[{"text": "示例", "url": "u", "id": "a"}])
    answer = acceptance.read_answer(chunks + [(5.0, packet("done", **refs).encode())])
    assert answer["first_delta_ms"] == 2 and answer["done_ms"] == 5
    assert answer["text"] == "示例" and answer["passages"] == refs["passages"]


@pytest.mark.parametrize("change", [
    {"part_id": "nmc-247375-05", "name": "蹄足与浮雕"},
    {"crop": [0, 0, 3000, 3000]},
])
def test_archive_rejects_misassigned_or_out_of_bounds_regions(monkeypatch, change):
    read = nmc_cases.read

    def modified(folder, name):
        content = read(folder, name)
        if name == "archive_regions.json":
            content["regions"][0].update(change)
        return content

    monkeypatch.setattr(nmc_cases, "read", modified)
    with pytest.raises(ValueError, match="旧图录"):
        nmc_cases.archive_views()


def test_historical_queries_exclude_reused_and_duplicate_sources():
    cases = nmc_cases.generate()
    archive = nmc_cases.archive_views()
    historical = nmc_cases.other_museum(cases, archive)
    assert len(historical) == 30
    assert {r["file"] for r in historical if r["uncertain"]} == {"henan-flute-2025.jpg", "henan-flute-2026.jpg"}
    assert {"blind/kehuang-ding.jpg", "supplement/owl-2007.jpg", "supplement/ding-2025.jpg"} <= {
        r["file"] for r in historical
    }
    assert all(r["source"] and r["credit"] and r["license"] for r in historical)
    cases[0]["url"] = historical[0]["source"].replace("_", " ")
    with pytest.raises(ValueError, match="重复"):
        nmc_cases.other_museum(cases, archive)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_oblique_crops_keep_their_own_focus(monkeypatch):
    monkeypatch.setattr(main.app, "state", State())
    monkeypatch.setattr(main, "Index", lambda _: None)
    errors = []
    async with main.lifespan(main.app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://testserver") as client:
        for key, target in [("nmc-252308", "nmc-252308-03"), ("nmc-249724", "nmc-249724-02")]:
            part = main.app.state.records[key].part(target)
            image = cv2.imdecode(np.frombuffer((DATA / part.original).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
            left, top, right, bottom = part.crop
            w, h = right-left, bottom-top
            for degrees in (0, 4, 20, -20, 25, -25, 30, -30):
                # Fixed center, width and height. Sample the oblique footprint from the whole photo.
                matrix = cv2.getRotationMatrix2D((w/2, h/2), -degrees, 1)
                matrix[:, 2] += (left, top)
                frame = cv2.warpAffine(image, matrix, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
                ok, photo = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 91])
                assert ok
                response = await client.post("/api/recognitions", data={"allow_cloud": "false"},
                                             files={"file": ("angle.jpg", photo.tobytes(), "image/jpeg")})
                result = response.raise_for_status().json()
                proposals = [(c["id"], (c["part"] or {}).get("id")) for c in result["candidates"]]
                if proposals != [(key, target)]:
                    errors.append((target, degrees, result["status"], proposals))
    assert not errors, errors


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_offline_delivery(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        raise AssertionError("offline browsing may not connect to the network")

    def unavailable(*args, **kwargs):
        raise RuntimeError("simulate unavailable index")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(main.app, "state", State())
    monkeypatch.setattr(main, "read_catalog", lambda: catalog.read_catalog(DATA, tmp_path))
    monkeypatch.setattr(main, "Index", unavailable)
    for key in ("DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    async with main.lifespan(main.app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://testserver") as client:
        state = (await client.get("/api/status")).json()
        assert not state["local_semantic"]
        assert state["configured"] == {"embedding": False, "chat": False}
        assert not state["images"] and not state["passages"]
        cards = (await client.get("/api/artifacts")).json()
        assert len(cards) >= 35 and len(cards) == state["count"]
        assert state["local"] and state["museum"] == catalog.MUSEUM
        for alias, key in [("四羊方尊", "nmc-250991"), ("司母戊鼎", "nmc-247255"), ("大盂鼎", "nmc-247375")]:
            found = (await client.get("/api/artifacts", params={"q": alias})).json()
            assert [c["id"] for c in found] == [key]
        assert not (await client.get("/api/artifacts", params={"q": "贾湖骨笛"})).json()
        first = cards[0]
        filters = {k: first[k] for k in ["dynasty", "material", "category"]}
        filters["q"] = first["name"]
        assert [r["id"] for r in (await client.get("/api/artifacts", params=filters)).json()] == [first["id"]]
        filters["material"] = "库外材料"
        assert (await client.get("/api/artifacts", params=filters)).json() == []
        sources, photos, parts = set(), set(), set()
        for card in cards:
            doc = (await client.get("/api/artifacts/" + card["id"])).json()
            assert doc["passages"] and doc["sources"] and doc["images"] and doc["parts"]
            assert len(doc["parts"]) == card["part_count"]
            assert card["museum"] == catalog.MUSEUM
            for part in doc["parts"]:
                assert part["text"] and part["tags"] and part["url"].startswith("https://www.chnmuseum.cn/")
                assert part["id"] not in parts
                parts.add(part["id"])
            for image in [*doc["images"], *(p["image"] for p in doc["parts"])]:
                image_response = await client.get(image["url"])
                assert image_response.status_code == 200
                assert image_response.headers["content-type"].startswith("image/")
                assert image["url"].startswith("/nmc/")
                photos.add(image["url"])
            sources.update(p["url"] for p in doc["passages"])
        assert len(photos) == state["photo_count"] and len(sources) >= len(cards)
        assert len(parts) == state["part_count"]
        if (ROOT / "frontend/dist/index.html").exists():
            page = await client.get("/")
            assert page.status_code == 200 and catalog.MUSEUM in page.text
        examples = (await client.get("/api/examples")).json()
        assert len(examples) == 8
        for example in examples[4:]:
            assert example["credit"] and example["description"] and example["license"]
            assert (await client.get(example["path"])).status_code == 200
        for example in examples[:4]:
            photo = (await client.get(example["path"])).content
            hit = (await client.post("/api/recognitions", files={"file": ("x.jpg", photo)})).json()
            assert hit["status"] == "matched"
            row, = hit["candidates"]
            part = row["part"]
            assert example["name"] == row["name"] + " · " + (part["name"] if part else "整体")
            answer = await client.post("/api/chat", json={
                "id": hit["id"], "artifact_id": row["id"], "question": "这里有什么特点？"})
            assert (part["text"] if part else row["summary"]) in answer.text
        # A query cut from the original, recompressed and rotated has never
        # appeared in the reference set. Verify the geometric path and focus.
        doc = (await client.get("/api/artifacts/" + first["id"])).json()
        annotation = next(p for p in doc["parts"] if p["image"]["crop"])
        with Image.open(DATA / annotation["image"]["original"]) as im:
            query = transformed(im.crop(tuple(annotation["image"]["crop"])))
        result = (await client.post("/api/recognitions", files={"file": ("part.jpg", query)})).json()
        assert result["status"] == "matched"
        assert result["candidates"][0]["id"] == first["id"]
        assert result["candidates"][0]["part"]["id"] == annotation["id"]
        blank = BytesIO()
        Image.new("RGB", (512, 512), "gray").save(blank, "JPEG")
        result = (await client.post("/api/recognitions", files={"file": ("x.jpg", blank.getvalue())})).json()
        assert result == {"status": "unmatched", "id": None, "candidates": [], "engine": "local",
                          "notice": None, "adjudicated": False}
        # Verify the final response, including manual resolution, not only SIFT top-1.
        report = await acceptance.audit(client, main.app.state.records)
        acceptance.validate_recognition(report["cases"])
        transformed_photos = report["summary"]["transformed"]
        assert transformed_photos["total"] == transformed_photos["reachable"] == state["photo_count"] == 247
        assert transformed_photos["wrong_direct"] == transformed_photos["wrong_part_candidate"] == 0
        gallery = report["summary"]["reference"]
        assert gallery["total"] == gallery["reachable"] == state["photo_count"]
        assert gallery["wrong_direct"] == 0
        assert gallery["confirm"] == 20  # the 3 protected records and their 17 details
        assert report["summary"]["outside"]["wrong_direct"] == 0
        assert report["summary"]["field"]["wrong_direct"] == 0
        assert report["summary"]["uncertain"]["total"] == 2
        assert report["summary"]["outside"]["total"] == 10
        assert report["summary"]["field"]["total"] == 9
        assert report["summary"]["field"]["direct"] >= 3
        assert report["summary"]["field"]["reachable"] >= 4
        assert report["legacy_splits"]["calibration"]["field"]["total"] == 4
        assert report["legacy_splits"]["test"]["field"]["total"] == 5
        assert report["legacy_splits"]["test"]["outside"]["total"] == 6
        assert report["splits"]["calibration"]["field"]["total"] == 7
        assert report["splits"]["test"]["field"]["total"] == 2
        assert report["splits"]["test"]["outside"]["total"] == 3
        assert len(report["cases"]) == 572
        for row in report["cases"]:
            assert row["engine"] == "local" and not row["adjudicated"]
            assert [c["id"] for c in row["displayed_candidates"]] == list(row["candidates"])
            stages = row["raw_rankings"]
            if row["group"] == "reference":
                assert stages["thumbnail_rmse"][0]["artifact_id"] == row["expected"]
                assert "sift_votes" not in stages
            if row["group"] == "transformed":
                assert stages["sift_votes"]
                assert stages["sift_inliers"][0]["artifact_id"] == row["expected"]
            for stage, ranks in stages.items():
                scores = [r["score"] for r in ranks]
                assert len(scores) <= 5 and scores == sorted(scores, reverse=stage != "thumbnail_rmse")
            answer = row["answer"]
            if row["reachable"]:
                assert answer["sources"] and answer["passages"] and answer["text"]
                assert 0 <= answer["first_delta_ms"] <= answer["done_ms"] <= answer["elapsed_ms"]
                doc = main.app.state.records[row["expected"]]
                focus = row["choice"]["part_id"] if row["choice"] else row["candidates"][doc.id]
                text = doc.part(focus).text if focus else doc.summary
                assert text in answer["text"]
                urls = {s["url"] for s in answer["sources"]}
                assert any(p["text"] == text and p["url"] in urls for p in answer["passages"])
            else:
                assert answer is None
        archive = report["splits"]["archive"]
        assert archive["field"]["total"] == 15 and archive["outside"]["total"] == 4
        assert archive["field"]["wrong_direct"] == archive["outside"]["wrong_direct"] == 0
        assert archive["field"]["object_hits"] >= 4
        assert 0 <= archive["field"]["object_top1"] <= archive["field"]["object_hits"]
        assert archive["crop"]["total"] == 8
        assert archive["crop"]["wrong_direct"] == 0
        assert archive["crop"]["part_labels"] == 8 and archive["field"]["part_labels"] == 2
        rows = [row for row in report["cases"] if row.get("split") == "archive"]
        assert len({row["source_sha256"] for row in rows}) == 19
        current = {row["source_sha256"] for row in report["cases"] if row.get("split") in ("test", "calibration")}
        assert len(current) == 21 and current.isdisjoint(r["source_sha256"] for r in rows)
        assert len({r["expected"] for r in rows if r["part"]}) == 9
        assert all(r["source"] and r["credit"] and r["license"] for r in rows)
        assert all(r["confirmed"] == (r["status"] == "confirm" and r["reachable"]) for r in rows)
        assert archive["crop"]["wrong_part_direct"] == archive["field"]["wrong_part_direct"] == 0
        for group in ("crop", "field"):
            assert archive[group]["part_proposed"] == archive[group]["part_correct"]
        external = report["splits"]["other_museum"]
        assert external["outside"]["total"] == 28 and external["uncertain"]["total"] == 2
        assert external["outside"]["wrong_direct"] == 0
        assert len({r["source_sha256"] for r in report["cases"] if "split" in r}) == 70
        for path in ("/.env", "/runtime/catalog.db", "/data/catalog.json", "/backend/cloud.py",
                     "/nmc/SHA256SUMS", "/api/examples/cases.json", "/eval/supplement/jin-2021.jpg",
                     "/images/lotus-hu.png"):
            assert (await client.get(path)).status_code == 404


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_optional_local_model_with_real_field_photos_and_misleading_visual_vote(monkeypatch, tmp_path):
    model = ROOT / "runtime/models/dinov2-small.onnx"
    if not model.is_file():
        pytest.skip("optional verified DINOv2 weights are not installed")

    async def choose_first(photo, references):
        return 1, False

    monkeypatch.setattr(semantic, "model_path", lambda: model)
    monkeypatch.setattr(main.app, "state", State())
    monkeypatch.setattr(main, "read_catalog", lambda: catalog.read_catalog(DATA, tmp_path))
    monkeypatch.setattr(main, "Index", lambda records: None)
    monkeypatch.setattr(main.cloud, "configured", lambda: {"embedding": True, "chat": False})
    monkeypatch.setattr(main.cloud, "choose_artifact", choose_first)
    async with main.lifespan(main.app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://testserver") as client:
        assert (await client.get("/api/status")).json()["local_semantic"]
        for name, key in [("nmc-siyang", "nmc-250991"), ("nmc-owl", "nmc-250872"),
                          ("nmc-owl-2", "nmc-250872"), ("nmc-owl-3", "nmc-250872")]:
            path = DATA / "nmc/images" / (name + ".jpg")
            row = await acceptance._check(client, path.read_bytes(), path.name, "field", key)
            assert row["status"] == "unmatched" and not row["displayed_candidates"]
            for stage in ("dinov2_full", "dinov2_center"):
                top = row["raw_rankings"][stage][0]
                assert top["artifact_id"] == key and .50 <= top["score"] < .70
        for name, key in [("nmc/eval/siyang-example.jpg", "nmc-250991"), ("eval/nmc-owl.jpg", "nmc-250872")]:
            photo = (DATA / name).read_bytes()
            result = (await client.post("/api/recognitions", data={"allow_cloud": "false"},
                                        files={"file": ("photo.jpg", photo)})).json()
            assert key in [c["id"] for c in result["candidates"]] and not result["adjudicated"]
        for name in ("henan-owl-2021", "henan-owl-2008", "cam-owl", "blind/kehuang-ding"):
            photo = (DATA / "eval" / (name + ".jpg")).read_bytes()
            result = (await client.post("/api/recognitions", data={"allow_cloud": "true"},
                                        files={"file": ("photo.jpg", photo)})).json()
            assert result["status"] == "confirm" and result["adjudicated"], name
            assert main.app.state.visits.get(result["id"]).selected is None


def test_dist_has_no_local_keys():
    for path in (ROOT / "frontend/dist").rglob("*"):
        if path.is_file():
            packed = path.read_bytes()
            for name in ("DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY"):
                key = os.getenv(name)
                if key and len(key) > 10 and key.encode() in packed:
                    raise AssertionError("Credential found in dist. Do not distribute.")


def test_candidate_boundary(monkeypatch):
    for key in ("MATCH_DIRECT", "MATCH_GAP", "MATCH_FLOOR"):
        monkeypatch.delenv(key, raising=False)
    assert decide([]) == ("unmatched", [])
    assert decide([("a", .73)]) == ("unmatched", [])
    assert decide([("a", .94), ("b", .93)]) == ("confirm", ["a", "b"])
    assert decide([("a", .94), ("b", .72)]) == ("matched", ["a"])
    for key in ["nmc-250872", "nmc-247218", "nmc-250793"]:
        assert decide([(key, .999)]) == ("confirm", [key])
