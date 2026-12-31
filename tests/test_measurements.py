"""The same sourced measurements should survive a fresh import and a snapshot upgrade."""
import json
import sqlite3
import shutil

import pytest

from backend import DATA, catalog
from scripts.collect_catalog import validate


def test_museum_measurements_and_previous_catalog(tmp_path):
    records = catalog.read_catalog(runtime=tmp_path)
    expected = {"nmc-250991": ["高58.6厘米", "器身高58.3厘米"],
                "nmc-247375": ["通高101.9厘米", "高102厘米"]}
    for key, facts in expected.items():
        detail = records[key].detail()
        entries = detail["measurements"]
        assert [m["label"] + m["value"] for m in entries] == facts
        assert len({m["url"] for m in entries}) == 2
        assert all(m["url"] in {p["url"] for p in detail["sources"]} for m in entries)
    assert records["nmc-247255"].detail()["measurements"] == []
    assert "短吻" not in records["nmc-250793"].parts[0].text
    # Reproduce a previous schema, retaining its old snapshot and rows separately.
    with sqlite3.connect(tmp_path / "nmc/catalog.db") as db:
        names = [row[1] for row in db.execute("pragma table_info(artifact)") if row[1] != "measurements"]
        db.execute("ALTER TABLE artifact RENAME TO legacy")
        db.execute("CREATE TABLE artifact AS SELECT " + ",".join(names) + " FROM legacy")
        db.execute("UPDATE snapshot SET fingerprint = 'old'")
    assert catalog.read_catalog(runtime=tmp_path)["nmc-250991"].measurements == records["nmc-250991"].measurements


def test_disallow_unreviewed_measurement_source(tmp_path):
    rows = json.loads((DATA / "catalog.json").read_bytes())
    rows[0]["measurements"] = [{"label":"高", "value":"9厘米", "title":"未核实", "url":"https://example.org/"}]
    (tmp_path / "catalog.json").write_text(json.dumps(rows), encoding="utf-8")
    shutil.copytree(DATA / "nmc", tmp_path / "nmc", ignore=shutil.ignore_patterns("eval", "images"))
    with pytest.raises(ValueError, match="测量"):
        validate(tmp_path)
