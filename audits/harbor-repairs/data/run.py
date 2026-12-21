"""Run one clean Docker container per item, mounting inputs read-only."""

import argparse
import concurrent.futures as cf
import json
from pathlib import Path
import subprocess
import time

IMAGE = "ghcr.io/snowflake-labs/data-eng-bench-base@sha256:44ba3dcf5690da2752aa8c0874ffe4c73b124ca0b61b8979b93fe2eb4643b5ca"


def run(row):
    name = row["id"]
    dest = args.out / (name + ".json")
    if dest.exists() and not args.force:
        return
    t = time.time()
    task = (args.root / name).resolve()
    mounts = {
        task: "/task",
        Path(__file__).with_name("check.py").resolve(): "/check.py",
    }
    mounts[Path(__file__).with_name("duckdb-cli.py").resolve()] = "/duckdb-cli.py"
    if args.patches:
        patch = (args.patches / (name + ".py")).resolve()
        assert patch.is_file()
        mounts[patch] = "/patch.py"
    models = [args.model] if args.model else row["models"]
    if not task.is_dir():
        raise FileNotFoundError(task)
    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--pids-limit",
        "240",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "2300m",
        "--cpus",
        "2",
        "--entrypoint",
        "python",
    ]
    for path, inside in mounts.items():
        command.extend(["-v", f"{path}:{inside}:ro"])
    command.extend([args.image, "-u", "/check.py", json.dumps(models), args.edit])
    if args.use_solution_project or (
        not args.patches and row.get("hub", {}).get("project_override")
    ):
        command.append("--use-solution-project")
    p = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        errors="replace",
        text=True,
    )
    (args.out / (name + ".log")).write_text(p.stdout)
    obs = [
        json.loads(x[12:])
        for x in p.stdout.splitlines()
        if x.startswith("OBSERVATION ")
    ]
    result = {"id": name, "exit": p.returncode, **(obs[-1] if obs else {})}
    dest.write_text(json.dumps(result, indent=2) + "\n")
    outcomes = {
        k: v["reward"]
        for k, v in result.items()
        if isinstance(v, dict) and "reward" in v
    }
    print(
        name,
        round(time.time() - t, 1),
        p.returncode,
        result.get("key"),
        outcomes,
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pool", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--image", default=IMAGE)
    parser.add_argument("--tasks", nargs="+")
    parser.add_argument("--patches", type=Path)
    parser.add_argument(
        "--edit",
        default="auto",
        choices=[
            "auto",
            "collapse",
            "double",
            "pair",
            "empty",
            "collapse,pair,empty",
            "auto,empty",
            "collapse,pair",
        ],
    )
    parser.add_argument(
        "--use-solution-project",
        action="store_true",
        help="Point the verifier to the standalone project created by the reference when supported",
    )
    parser.add_argument("--model")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    rows = json.loads(args.pool.read_text())[args.start : args.limit]
    if args.tasks:
        rows = [x for x in rows if x["id"] in args.tasks]
    assert rows
    args.out.mkdir(exist_ok=True, parents=True)
    with cf.ThreadPoolExecutor(args.workers) as ex:
        list(ex.map(run, rows))
