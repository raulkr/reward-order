"""Stockout Risk sensitivity test after the primary duplicate probe also failed idempotency.

Run with three paths: Hub task root, prepare.py output folder and fresh output
directory. Publish only ordered-duplicate.json. No agent artifacts are used.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from prepare import DATA, apply, change, check_files, digest

TASK = "dbt-inventory-stockout-risk"
UNORDERED = "select * from audit_rows limit 1"
ORDERED = "select * from audit_rows order by all limit 1"


def run(hub, patched, out):
    records = json.loads((DATA / "results.json").read_text())
    row = records["tasks"][TASK]
    check_files(hub / TASK, row["hashes"])
    base = (hub / TASK / "tests/test_outputs.py").read_bytes()
    patch = (DATA / "patches" / (TASK + ".patch")).read_bytes()
    _, before, after = change(TASK, patch)
    _, candidate = apply(base, before, after)
    if (patched / (TASK + ".py")).read_bytes() != candidate:
        raise ValueError("Wrong candidate verifier")
    out.mkdir(parents=True, exist_ok=False)
    for name in ("run.py", "duckdb-cli.py"):
        shutil.copyfile(DATA / name, out / name)
    helper = (DATA / "check.py").read_text()
    if helper.count(UNORDERED) != 1:
        raise ValueError("Unexpected original duplicate selector")
    (out / "check.py").write_text(helper.replace(UNORDERED, ORDERED))
    pool = out / "pool.json"
    pool.write_text(json.dumps([row]))
    results = {}
    for arm in ("baseline", "candidate"):
        dest = out / arm
        cmd = [
            sys.executable,
            str(out / "run.py"),
            str(pool),
            str(hub),
            str(dest),
            "--workers",
            "1",
            "--tasks",
            TASK,
            "--model",
            row["hub"]["model"],
            "--edit",
            "double",
        ]
        if arm == "candidate":
            cmd.extend(["--patches", str(patched)])
        subprocess.run(cmd, check=True)
        obs = json.loads((dest / (TASK + ".json")).read_text())
        log = (dest / (TASK + ".log")).read_text()
        obs["failed_tests"] = re.findall(
            r"^FAILED \S*test_outputs\.py::([A-Za-z0-9_:]+)", log, re.MULTILINE
        )
        results[arm] = obs
    checks = {
        "baseline_verified": results["baseline"].get("tests") == digest(base),
        "candidate_verified": results["candidate"].get("tests") == digest(candidate),
        "matched_inputs": all(
            obs["exit"] == obs.get("solve") == 0
            and obs.get("sql_sha256") == row["hub"]["sql_sha256"]
            and obs.get("before") == row["hub"]["before"]
            and obs.get("double", {}).get("after") == row["hub"]["double"]["after"]
            and obs["double"].get("applied") is True
            for obs in results.values()
        ),
        "references_pass": all(
            obs.get("reference", {}).get("reward") == 1 for obs in results.values()
        ),
        "baseline_accepts_duplicate": results["baseline"]
        .get("double", {})
        .get("reward")
        == 1,
        "candidate_rejects_only_expected": (
            results["candidate"].get("double", {}).get("reward") == 0
            and results["candidate"]["double"]["errors"] == 0
            and results["candidate"]["failed_tests"] == ["test_grain_uniqueness"]
        ),
    }
    result = {
        "task": TASK,
        "method": "Secondary control only. Sort the reference output on all columns before selecting a row to repeat. Each verifier runs from a fresh image. No agent outputs were changed.",
        "dataset_sha256": records["digest"],
        "patch_sha256": digest(patch),
        "primary_selector": UNORDERED,
        "secondary_selector": ORDERED,
        "primary_helper_sha256": digest(helper.encode()),
        "secondary_helper_sha256": digest((out / "check.py").read_bytes()),
        **results,
        "checks": checks,
    }
    (out / "ordered-duplicate.json").write_text(json.dumps(result, indent=2) + "\n")
    if not all(checks.values()):
        raise SystemExit("Inspect ordered-duplicate.json for incomplete checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("hub", "patched", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
