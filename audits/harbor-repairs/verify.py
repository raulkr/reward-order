"""Verify evidence, de-duplication, summary counts, scores and rendered files offline."""

import csv
import io
import json
import tempfile
from pathlib import Path

from render import render
from report import OUT, assemble, load, write


def verify_snow(v, meta, source):
    assert v["id"] == meta["id"]
    assert v["exit"] == 0 and v["solve"] == 0
    if source != "fixrun":
        which = "hashes" if source in ("hub", "follow") else "head_hashes"
        assert v["tests"] == meta[which]["tests/test_outputs.py"]
    assert v["reference"]["reward"] in [0, 1]
    for k in ("collapse", "pair", "double", "empty", "omit"):
        if k not in v:
            continue
        e = v[k]
        if not e.get("applied"):
            assert source not in ("fixrun", "hub") or meta.get("decision")
            continue
        assert e.get("build", 0) == 0 and 0 <= e["reward"] <= 1
        n = v["before"]["rows"]
        if k == "omit":
            assert (
                n == e["after"]["rows"] == 0
                and e["after"]["columns"] == v["before"]["columns"] - 1
            )
            continue
        assert n > 0 and e["after"]["rows"] == {"empty": 0, "double": n + 1}.get(k, n)
        if k in ("pair", "collapse"):
            assert n == v["before"]["distinct"] and n > 1
            assert e["after"]["distinct"] == (n - 1 if k == "pair" else 1)
        if e["reward"] == 1:
            assert e["exit"] == 0 and e["failed"] == 0 and e["errors"] == 0
        if source == "fixrun":
            assert e["reward"] < 1 and e["failed"] > 0 and e["errors"] == 0
            assert e["after"] == meta["mainrun"][k]["after"]
            assert meta["mainrun"][k]["reward"] == 1


def verify(data):
    rows = data["tasks"]
    older = set(load("../terminal-bench-4.1/results.json")["tasks"])
    hashes = set()
    for bench in ("harbor-100", "graders-100"):
        old = json.loads((OUT.parent / bench / "results.json").read_text())["tasks"]
        older.update(r["id"] for r in old)
        for r in old:
            hashes.add(r.get("test_sha256"))
            hashes.update(r.get("python_sha256", {}).values())
    assert len(older) == 210 and older.isdisjoint(r["id"] for r in rows)
    assert (
        len({r["id"] for r in rows})
        == len({r["hub_task_sha256"] for r in rows})
        == len({r["shape"] for r in rows})
        == len(rows)
    )
    assert len({r["name"] for r in rows}) == len(rows)
    assert all(len(r["hub_task_sha256"]) == len(r["shape"]) == 64 for r in rows)
    assert (
        len(
            {
                r["evidence"]["main_shape"]
                for r in rows
                if r["benchmark"] == "Reasoning Gym"
            }
        )
        == 35
    )
    for r in rows:
        e = r["evidence"]
        if r["benchmark"] == "Reasoning Gym":
            for version in ("release", "main", "words", "local"):
                assert e[version]["reference"] == e[version]["padding"] == 1
                assert e[version].keys() == e["release"].keys()
                assert all(v is None or 0 <= v <= 1 for v in e[version].values())
            assert r["status"] != "gap" or r["method"]
        else:
            assert e["hashes"]["tests/test_outputs.py"] not in hashes
            for source in ("hub", "follow", "mainrun", "fixrun"):
                if source in e:
                    verify_snow(e[source], e, source)
            assert r["reference"] is not None
            if r.get("project_pr"):
                v = e["project_fix"]
                assert (
                    v["id"] == r["id"]
                    and v["reference"]["reward"] == r["reference"] == 1
                )
                assert v["collapse"]["reward"] == r["variant"] == 0
                assert v["collapse"]["failed"] == 1 and v["collapse"]["applied"]
                assert v["collapse"]["after"] == e["hub"]["collapse"]["after"]
                assert (
                    "project_override" not in v
                    and e["hub"]["project_override"] == "/app/dbt_project"
                )
                assert r["method"] is None
            if r["flagged"]:
                assert e["decision"]
            if r["status"] == "no_flag":
                assert r["reference"] == 1 and 0 <= r["variant"] < 1
            if r["status"] == "gap":
                assert r["variant"] == 1 or r.get("corrected_variant") == 1
        if r["pr"]:
            assert r["status"] == "gap" and r["method"]
        if r["method"]:
            assert r["main_variant"] == r["main_reference"] == r["fixed_reference"] == 1
            assert 0 <= r["fixed_variant"] < 1
    assert len(rows) == 100
    assert data["summary"]["by_benchmark"] == {
        "Data Engineering Bench": 65,
        "Reasoning Gym": 35,
    }
    assert data["summary"]["patch_validated"] == sum(bool(x["method"]) for x in rows)
    assert (
        len(list(csv.DictReader(io.StringIO((OUT / "results.csv").read_text())))) == 100
    )


if __name__ == "__main__":
    data = assemble()
    verify(data)
    with tempfile.TemporaryDirectory() as tmp:
        write(data, Path(tmp))
        render(data, Path(tmp))
        for name in ["results.json", "results.csv", "index.html"]:
            assert (Path(tmp) / name).read_bytes() == (OUT / name).read_bytes(), name
    print(
        "Verified 100 new grader IDs, distinct syntax fingerprints, raw comparisons and published files."
    )
