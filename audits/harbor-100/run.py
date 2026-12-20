"""Launch one fresh, no-network Docker container per selected task and pass."""

import argparse
import concurrent.futures as cf
import json
import subprocess
import sys
import time
from pathlib import Path

from select_tasks import GROUPS

ROOT = Path(__file__).resolve().parent
IMAGE = "reward-order:calc-100"
BASE = "python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14"


def invoke(row, followup=False):
    task, dest = row
    family, name = task.parent.name, task.name
    mount = "original" if followup and family == "dabstep" else "tests"
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--memory=1400m",
        "--pids-limit=160",
        "--cpus=1.5",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-v",
        f"{ROOT}:/probe:ro",
        "-v",
        f"{task}/tests:/{mount}:ro",
    ]
    if family == "bird-bench":
        cmd += ["-v", f"{task}/environment/db.sqlite:/app/db.sqlite:ro"]
    image = IMAGE if family == "spreadsheetbench-verified" else BASE
    script = ["/probe/followup.py", "--inside"] if followup else ["/probe/exercise.py"]
    cmd += [image, "python", *script, family, name]
    t = time.monotonic()
    res = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if res.returncode:
        print("ERROR", family, name, res.stderr[-520:], file=sys.stderr, flush=True)
        return False
    rec = json.loads(res.stdout)
    rec.update({"benchmark": family, "id": name})
    dest.write_text(json.dumps(rec, sort_keys=True) + "\n")
    print(f"{family}/{name}   {time.monotonic() - t:.1f}s", flush=True)
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("-j", type=int, default=3, choices=range(1, 7))
    p.add_argument("--family", choices=[*GROUPS, "bird-bench"])
    p.add_argument("--only", nargs="*")
    args = p.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    queue = []
    for family in (
        [args.family]
        if args.family
        else ["spreadsheetbench-verified", "bird-bench", "officeqa", "arc_agi_2", "dabstep"]
    ):
        tasks = sorted((args.source.resolve() / family).iterdir())
        if len(tasks) != 20:
            raise ValueError(f"Expected 20 tasks for {family}")
        for task in tasks:
            if not args.only or task.name in args.only:
                queue.append((task, args.output / (family + "--" + task.name + ".json")))
    if not queue:
        raise ValueError("No matched tasks")
    with cf.ThreadPoolExecutor(args.j) as pool:
        success = list(pool.map(invoke, queue))
    print(sum(success), "of", len(success), "completed.")
    raise SystemExit(0 if all(success) else 1)


if __name__ == "__main__":
    main()
