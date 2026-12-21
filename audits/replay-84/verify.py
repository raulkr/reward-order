"""Verify the published study without an API, a model, Docker or network access."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from render import render
from report import load_parts, summarize, write_csv
from grade import IMAGE

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT.parents[1] / "docs/replay-84"


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(hosted=None):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    bundle = read(PUBLIC / "results.json")
    pins = read(ROOT / "provenance.json")
    roster = {r["trial"]: r for r in read(ROOT / "roster.json")}
    jobs = {s["agent"]: s for s in read(ROOT / "submissions.json")}
    projects = read(ROOT / "overlays.json")
    archives = {r["trial"]: r for r in read(ROOT / "archives.json")}
    rows = bundle["trials"]
    by_id = {r["trial"]: r for r in rows}
    assert len(roster) == len(rows) == 84 and len(pins["tasks"]) == 14
    assert set(by_id) == set(projects) == set(archives) == set(roster)
    assert bundle["image"] == IMAGE and bundle["dataset_sha256"] == pins["dataset_sha256"]
    assert Counter(r["snapshot"] for r in rows) == {"absent": 42, "empty": 42}
    assert Counter((r["agent"], r["task"]) for r in rows) == {
        (agent, task): 3 for agent in jobs for task in pins["tasks"]}
    assert len({r["overlay_sha256"] for r in rows}) == 84
    counts, added, failed_added = Counter(), 0, 0
    parts = load_parts(hosted) if hosted else None
    for uid, row in by_id.items():
        if parts:
            assert all(row[k] == v for k, v in parts[uid].items())
        assert all(row[k] == v for k, v in roster[uid].items())
        assert row["source"] in jobs[row["agent"]]["jobs"]
        assert row["source"].endswith("/" + row["job"])
        assert all(row[k] == projects[uid][k] for k in ("overlay_sha256", "files", "method"))
        assert all(row[k] == archives[uid][k] for k in ("archive_sha256", "snapshot"))
        pin = pins["tasks"][row["task"]]
        assert row["digest"] == "sha256:" + pin["task_sha256"]
        old, base, patch = [row[k] for k in ("archived", "original", "patched")]
        assert old["reward"] == row["score"] == base["reward"] == patch["reward"]
        assert base["tests_sha256"] == pin["baseline_sha256"]
        assert patch["tests_sha256"] == pin["candidate_sha256"]
        assert base["state"] == patch["state"] == "scored"
        for x in (old, base, patch):
            assert x["collected"] == sum(x[k] for k in ("passed", "skipped", "failed", "errors")) > 0
            assert x["failed"] == len(x["failed_ids"]) and x["errors"] == len(x["error_ids"])
        assert not row["new_failures"] and not row["new_errors"] and not row["removed_tests"]
        assert row["matches_archived_tests"] == (old["status_sha256"] == base["status_sha256"])
        if old["state"] == "test_error":
            assert uid == "d794925c-8ef4-465d-860b-b8a9b929f338"
            assert old["errors"] == 5 and not row["matches_archived_tests"]
            assert base["failed_ids"] == patch["failed_ids"] == ["test_reconciliation"]
            assert row["outcome"] == "execution_error"
            continue
        assert old["state"] == "scored" and row["matches_archived_tests"]
        assert row["outcome"] == ("pass" if base["reward"] else "fail")
        assert row["failure_sites"]["historical_sites_match"] is True
        assert row["failure_sites"]["patched_sites_match"] is True
        assert base["failed_ids"] == patch["failed_ids"] and base["skipped"] == patch["skipped"]
        assert patch["passed"] - base["passed"] == row["added_tests"] in (0, 1)
        if row["added_tests"]:
            assert not patch["skipped"]
        counts[(base["reward"], patch["reward"])] += 1
        added += row["added_tests"]
        failed_added += row["added_tests"] * (1 - base["reward"])
    assert counts == {(1, 1): 55, (0, 0): 28} and (added, failed_added) == (41, 24)
    assert bundle["summary"] == summarize(rows) and bundle["summary"]["project_files"] == 718
    for task in pins["tasks"]:
        assert bundle["tasks"][task] == summarize([r for r in rows if r["task"] == task])
    for agent, passes, total in (("jitto-build", 29, 41), ("data-agent", 26, 42)):
        group = summarize([r for r in rows if r["agent"] == agent])
        assert group["comparable"] == total and group["patched_passes"] == passes
        assert all(bundle["agents"][agent][k] == v for k, v in group.items())

    repeats = bundle["local_crosscheck"]
    assert len({r["trial"] for r in repeats}) == len(repeats) == 33
    assert len({(by_id[r["trial"]]["agent"], by_id[r["trial"]]["task"]) for r in repeats}) == 28
    for repeat in repeats:
        row = by_id[repeat["trial"]]
        for arm in ("original", "patched"):
            assert repeat[arm + "_same"] and all(row[arm][k] == v for k, v in repeat[arm].items())
        assert repeat["same_sites"]

    controls = read(PUBLIC / "controls.json")
    assert digest(PUBLIC / "controls.json") == bundle["controls_sha256"]
    assert bundle["controls"] == controls["summary"]
    assert bundle["control_interpretation"]["edited_references_losing_credit"] == 14
    assert bundle["control_interpretation"]["isolated_rejections"] == 13
    assert bundle["automation"]["recovery_methods"] == {
        "file_calls": 42, "literal_writes": 16, "isolated_edits": 26}
    assert set(controls["tasks"]) == set(pins["tasks"])
    data = ROOT.parent / "harbor-repairs/data"
    assert controls["baseline_source_sha256"] == digest(data / "results.json")
    for task, c in controls["tasks"].items():
        pin = pins["tasks"][task]
        assert pin["patch_sha256"] == digest(data / "patches" / (task + ".patch"))
        b, p, op = c["baseline"], c["candidate"], c["edit"]
        assert b["tests"] == pin["baseline_sha256"] and p["tests"] == pin["candidate_sha256"]
        assert b["reference"]["reward"] == p["reference"]["reward"] == 1
        assert b[op]["reward"] == 1 and p[op]["reward"] == 0 and not p[op]["errors"]
        assert c["checks"]["matched_inputs"] and c["checks"]["kept_reference"]
        assert c["checks"]["passed"] == (task != "dbt-inventory-stockout-risk")
        assert c["expected_failure"] in ([s.split("::")[-1] for s in c["observed_failed_tests"]]
                                        + c["observed_failed_components"])
    for name, sha in bundle["diagnostics_sha256"].items():
        assert digest(PUBLIC / name) == sha
    assert all(read(PUBLIC / "ordered-duplicate.json")["checks"].values())

    profile = read(PUBLIC / "profile.json")
    check = by_id[profile["trial"]]
    assert check["outcome"] == "execution_error" and not profile["included_in_score_comparison"]
    assert profile["overlay_sha256"] == check["overlay_sha256"] and profile["image"] == IMAGE
    assert profile["archived"]["status_sha256"] == check["archived"]["status_sha256"]
    assert profile["original"]["status_sha256"] == check["archived"]["status_sha256"]
    for label, errors in (("original", 5), ("patched", 6)):
        assert profile[label]["tests_sha256"] == check[label]["tests_sha256"]
        assert profile[label]["errors"] == errors and profile[label]["missing_profile"]

    with TemporaryDirectory() as name:
        path = Path(name)
        (path / "results.json").write_bytes((PUBLIC / "results.json").read_bytes())
        write_csv(rows, path / "results.csv")
        render(path)
        for f in ("results.csv", "index.html"):
            assert digest(path / f) == digest(PUBLIC / f)
    with (PUBLIC / "results.csv").open() as f:
        assert {r["trial"] for r in csv.DictReader(f)} == set(by_id)
    print("Verified 84 trials, 83 comparable pairs, 0 changes, 33 local repeats and 14 controls.")
    if parts:
        print("All hosted observations match the downloaded workflow artifacts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosted", type=Path, help="Folder containing task-*/observations.json")
    verify(**vars(parser.parse_args()))
