"""Reusable action backend for Python Harbor tasks. No tasks are imported here."""

import argparse
import concurrent.futures
import re
import subprocess
import tempfile
from pathlib import Path

from pinned import check, locked, write
from python_adapter import evaluate


def unique_name(path):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,127}", path.name):
        raise ValueError("Invalid task ID")
    return path.name


def classify(result):
    if result.get("error"):
        return "error"
    if result["reference"] != 1 or result["roundtrip"] != 1:
        return "control"
    if result["second"] and any(
        result["second"][k]["reward"] != 1 for k in ("reference", "roundtrip")
    ):
        return "control"
    if result["repeat_flags"]:
        return "repeat"
    if result["partial"]:
        return "partial"
    if result["flags"]:
        return "unstable"
    if not any(r.get("events") for r in result["first"].values()):
        return "unexercised"
    return "no_flag"


def batch(paths, out, jobs=2):
    if not paths or len(set(unique_name(x) for x in paths)) != len(paths):
        raise ValueError("No tasks selected or duplicate task names")
    out.mkdir(exist_ok=False, parents=True)

    def one(task):
        name = unique_name(task)
        try:
            with tempfile.TemporaryDirectory(prefix="grader-", dir=out) as t:
                report = evaluate(task, Path(t))
        except (
            RuntimeError,
            ValueError,
            OSError,
            subprocess.SubprocessError,
            KeyError,
        ) as exc:
            report = {"error": type(exc).__name__}
            # RuntimeError messages come from the adapter, never task logs.
            if type(exc) is RuntimeError:
                report["detail"] = str(exc)
        report.update(id=name, state=classify(report))
        write(out / (name + ".json"), report)
        print(
            name,
            report["state"],
            report.get("attempts", 0),
            report.get("flags", []),
            flush=True,
        )
        return report

    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as workers:
        return list(workers.map(one, paths))


def selected(root, families):
    plan = locked()
    rows = [r for r in plan["tasks"] if r["family"] in families]
    for r in rows:
        check(root, r)
    return [root / r["id"] for r in rows]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    opts = ap.parse_args()
    batch(selected(opts.root, ["bigcode", "unitsyn"]), opts.out, opts.jobs)
