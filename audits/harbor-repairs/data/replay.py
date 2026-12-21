"""Re-run the selected Harbor tasks, optionally replaying upstream and patch versions.

Use an empty working folder for new results. The downloaded dataset and pinned
GitHub checkout must be present locally. See README.md for setup commands.
"""

import argparse
import json
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

from grain import propose

HERE = Path(__file__).resolve().parent


def check(folder, hashes):
    for path, digest in hashes.items():
        source = folder / path
        if sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected file contents at {source}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("hub", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--source", type=Path, help="Pinned data-eng-bench tasks directory")
    p.add_argument("--tasks", nargs="+", help="Subset of the published sample")
    p.add_argument("--workers", type=int, default=2)
    args = p.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    records = json.loads((HERE / "results.json").read_text())["tasks"]
    names = args.tasks or list(records)
    selected = [records[name] for name in names]
    for row in selected:
        name = row["id"]
        check(args.hub / name, row["hashes"])
        if args.source:
            check(args.source / name, row["head_hashes"])
    pool = out / "pool.json"
    pool.write_text(json.dumps(selected, indent=2))

    def run(root, label, options=()):
        cmd = [
            sys.executable,
            str(HERE / "run.py"),
            str(pool),
            str(root),
            str(out / label),
            "--workers",
            str(args.workers),
            *options,
        ]
        subprocess.run(cmd, check=True)

    run(args.hub, "hub")
    if args.source:
        for row in selected:
            name = row["id"]
            if "correction" in row:
                temp = out / "restored" / name
                shutil.copytree(args.hub / name, temp)
                shutil.copyfile(
                    args.source / name / "solution/solve.sh", temp / "solution/solve.sh"
                )
            for stage in ("follow", "mainrun", "fixrun", "project_fix"):
                if stage not in row:
                    continue
                recorded = row[stage]
                if stage == "follow" and "correction" not in row:
                    continue
                root = out / "restored" if stage == "follow" else args.source
                ops = ",".join(
                    k
                    for k in ("collapse", "pair", "double", "empty", "omit")
                    if k in recorded
                )
                flags = ["--tasks", name, "--edit", ops or "auto"]
                if recorded.get("model"):
                    flags.extend(["--model", recorded["model"]])
                if stage in ("fixrun", "project_fix"):
                    if (
                        stage == "fixrun"
                        and row.get("method", "generated") == "generated"
                    ):
                        _, _, proposed = propose(
                            args.source / name, recorded["model"], recorded["key"]
                        )
                        if sha256(proposed.encode()).hexdigest() != recorded["tests"]:
                            raise ValueError("Generated change differs for " + name)
                    dest = out / "patches"
                    dest.mkdir(exist_ok=True)
                    patch = HERE / "patches" / (name + ".patch")
                    subprocess.run(
                        [
                            "git",
                            "apply",
                            "--include=tasks/" + name + "/tests/test_outputs.py",
                            "--check",
                            str(patch),
                        ],
                        cwd=args.source.resolve().parent,
                        check=True,
                    )
                    # Apply only to a disposable copy, never to the supplied repository.
                    folder = out / "temp" / name
                    target = folder / "tasks" / name / "tests/test_outputs.py"
                    target.parent.mkdir(parents=True)
                    shutil.copyfile(
                        args.source / name / "tests/test_outputs.py", target
                    )
                    subprocess.run(
                        ["patch", "-p1", "-i", str(patch)], cwd=folder, check=True
                    )
                    check(target.parent, {"test_outputs.py": recorded["tests"]})
                    shutil.copyfile(target, dest / (name + ".py"))
                    flags.extend(["--patches", str(dest)])
                run(root, stage, flags)
    mismatches = []
    for row in selected:
        for stage in ("hub", "follow", "mainrun", "fixrun", "project_fix"):
            src = out / stage / (row["id"] + ".json")
            if not src.is_file():
                continue
            actual = json.loads(src.read_text())
            record = row[stage]
            if actual.get("tests") != record["tests"]:
                raise ValueError("Verifier differs")
            for op in ["reference", "collapse", "pair", "double", "empty", "omit"]:
                if op not in record:
                    continue
                expected = record[op]
                new = actual.get(op, {})
                if any(
                    expected.get(k) != new.get(k)
                    for k in ("reward", "after", "applied")
                ):
                    mismatches.append((row["id"], stage, op))
    print(json.dumps({"sample": len(names), "differences": mismatches}, indent=2))
    if mismatches:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
