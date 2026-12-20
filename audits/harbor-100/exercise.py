"""Runs only inside a fresh offline Docker container. Emits counts and rewards, no answers."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

tests = Path("/tests")
logs = Path("/logs/verifier")
modes = ("reference", "equivalent", "wrong", "missing", "boundary")


def submit():
    out = logs / "reward.txt"
    out.unlink(missing_ok=True)
    result = subprocess.run(
        ["bash", "/tests/test.sh"], cwd="/app", check=False, capture_output=True, timeout=150
    )
    transcript = result.stdout + result.stderr
    if not out.exists() or result.returncode not in (0, 1):
        raise RuntimeError(f"Grader did not finish normally ({result.returncode})")
    if b"Traceback (most recent call last)" in transcript:
        raise RuntimeError("Unexpected exception in grader")
    score = float(out.read_text().strip())
    if not 0 <= score <= 1:
        raise ValueError("Invalid reward")
    return score, transcript


def workbook_cases():
    import sheet

    rewards, checks = {}, {}
    for mode in modes:
        for folder in (Path("/app/output"), Path("/tmp/answer_files")):
            if folder.exists():
                shutil.rmtree(folder)
        Path("/app/output").mkdir()
        stats = {} if mode == "missing" else sheet.prepare(tests, mode)
        rewards[mode], text = submit()
        if b"SKIP (" in text:
            raise RuntimeError("No workbook source")
        checks[mode] = {
            "no_edit": bool(stats.get("no_op")),
            "workbooks": stats.get("workbooks", 0),
            "edited_cells": stats.get("cells_changed", 0),
            "tab_styles": stats.get("tab_colors_changed", 0),
            "formula_targets": stats.get("formula_targets", 0),
            "reported_conversions": text.lower().count(b"convert "),
            "value_difference": b"Value diff at" in text,
        }
    return {"scores": rewards, "detail": checks, "boundary_kind": "clear_target"}


def run(task, family):
    logs.mkdir(parents=True, exist_ok=True)
    Path("/app").mkdir(exist_ok=True)
    Path("/testbed").mkdir(exist_ok=True)
    if family == "spreadsheetbench-verified":
        return workbook_cases()
    from variants import variants

    path, controls, detail = variants(family, task)
    scores = {}
    assert tuple(controls) == modes
    for label, payload in controls.items():
        path.unlink(missing_ok=True)
        if payload is not None:
            path.write_text(payload, encoding="utf-8")
        score, log = submit()
        if family == "bird-bench" and label != "missing" and b"Evaluation error" in log:
            raise RuntimeError("Grader reported SQL error")
        if family == "officeqa" and label != "missing" and b"ERROR:" in log:
            raise RuntimeError("Grader reported evaluation error")
        scores[label] = score
    return {"scores": scores, **detail}


if __name__ == "__main__":
    family, name = sys.argv[1:]
    print(json.dumps(run(name, family), sort_keys=True))
