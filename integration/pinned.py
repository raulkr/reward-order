"""Execute the locked benchmark plan. Inputs are checked before invoking Docker."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "audits/holdout-100/plan.json"
SQL = ROOT / "audits/harbor-repairs/data"
GYM = ROOT / "audits/harbor-repairs/reasoning"


def read(path):
    return json.loads(path.read_text())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def locked():
    plan = read(PLAN)
    for path, expected in plan["rules"].items():
        if sha(ROOT / path) != expected:
            raise ValueError("Rule digest changed: " + path)
    if (
        len({r["id"] for r in plan["tasks"]})
        != len({r["shape"] for r in plan["tasks"]})
        or len(plan["tasks"]) != 100
    ):
        raise ValueError("Invalid roster")
    return plan


def check(root, row):
    dest = root / row["id"]
    if dest.is_symlink() or not dest.is_dir():
        raise ValueError("Invalid task path")
    actual = {}
    for x in dest.rglob("*"):
        if x.is_symlink():
            raise ValueError("Unexpected symlink")
        if x.is_file():
            actual[x.relative_to(dest).as_posix()] = sha(x)
    if actual != row["files"]:
        raise ValueError("Input digest or inventory changed: " + row["id"])


def sql(rows, root, out, source, jobs):
    inp = out / "pool.json"
    write(inp, rows)
    subprocess.run(
        [
            sys.executable,
            SQL / "run.py",
            inp,
            root,
            out / "observed",
            "--workers",
            str(jobs),
        ],
        check=True,
    )
    if source:
        for row in rows:
            for path in [
                "tests/test_outputs.py",
                "instruction.md",
                "solution/solve.sh",
                "tests/test.sh",
            ]:
                src = source / row["id"] / path
                if not src.is_file() or src.is_symlink():
                    raise ValueError("Missing upstream input")
        args = [
            sys.executable,
            SQL / "replay_fixes.py",
            inp,
            out / "observed",
            root,
            source,
            out / "proposals",
            out / "before",
            out / "after",
        ]
        with (out / "changes.json").open("w") as f:
            subprocess.run(args, stdout=f, check=True)


def gym(rows, root, out, source, jobs=1):
    write(out / "sample.json", {r["id"]: r["gym"] for r in rows})
    for name in ["probe.py", "repair_words.py"]:
        shutil.copyfile(GYM / name, out / name)

    def run(version, tree=None):
        args = ["bash", GYM / "run.sh", version, root]
        if tree:
            args.append(tree)
        with (out / (version + ".json")).open("w") as f:
            subprocess.run(args, cwd=out, stdout=f, check=True, timeout=480)

    run("release")
    if source:
        run("main", source)
        edited = out / "edited"
        for d in ("reasoning_gym", "tests"):
            shutil.copytree(
                source / d,
                edited / d,
                ignore=shutil.ignore_patterns("__pycache__", ".git"),
            )
        subprocess.run(
            [sys.executable, out / "repair_words.py", edited, out / "main.json"],
            check=True,
        )
        changed = [
            r["id"]
            for r in rows
            if sha(edited / r["gym"]["main"]["file"])
            != sha(source / r["gym"]["main"]["file"])
        ]
        write(out / "changes.json", changed)
        if changed:
            run("patched", edited)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("family", choices=["dbt", "gym"])
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    args = p.parse_args()
    bunch = [r for r in locked()["tasks"] if r["family"] == args.family]
    for row in bunch:
        check(args.root, row)
    args.out.mkdir(parents=True, exist_ok=False)
    (sql if args.family == "dbt" else gym)(
        bunch,
        args.root.resolve(),
        args.out.resolve(),
        args.source.resolve() if args.source else None,
        args.jobs,
    )
