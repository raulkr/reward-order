"""GitHub Actions entry point. Inspect local Python Harbor tasks or replay a locked sample."""

import argparse
import json
import os
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from pinned import ROOT, check, gym, locked, sql, write
from python_run import batch, selected, unique_name


def changed(workspace, base):
    if not base:
        return None
    if not re.fullmatch(r"[0-9a-f]{40}", base):
        raise ValueError("Expected a full base SHA")
    cmd = [
        "git",
        "-C",
        str(workspace),
        "diff",
        "--no-ext-diff",
        "--name-only",
        "--no-renames",
        "-z",
        base + "...HEAD",
        "--",
    ]
    files = subprocess.check_output(cmd).decode().split("\0")
    return {Path(p) for p in files if p}


def discover(workspace, folder, base):
    workspace = workspace.resolve()
    if Path(folder).is_absolute() or ".." in Path(folder).parts:
        raise ValueError("Use a relative task root")
    root = workspace / folder
    if root.resolve() != root or not root.is_dir():
        raise ValueError("Missing or linked task root")
    files = changed(workspace, base)
    matches = []
    unsupported = []
    for p in sorted(root.rglob("task.toml")):
        if p.is_symlink() or p.resolve() != p:
            raise ValueError("Linked task")
        d = p.parent
        if files is not None and not any(
            (workspace / f).is_relative_to(d) for f in files
        ):
            continue
        name = unique_name(d)
        if (
            (d / "solution/solution.py").is_file()
            and (d / "tests/test_solution.py").is_file()
        ) or (
            (d / "solution/solve.sh").is_file()
            and (d / "tests/test_outputs.py").is_file()
            and not (d / "solution/solve.sh").is_symlink()
            and not (d / "solution").is_symlink()
            and (d / "solution/solve.sh").stat().st_size <= 2_000_000
            and b"cat > /workspace/solution.py << 'EOF'\n"
            in (d / "solution/solve.sh").read_bytes()
        ):
            matches.append(d)
        else:
            unsupported.append({"id": name, "state": "unsupported"})
    if not matches and not unsupported and files is None:
        raise ValueError("No Harbor task.toml found")
    return matches, unsupported


def build(dockerfile, tag):
    # Use a minimal trusted build context even when the benchmark checkout is untrusted.
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for part in ["Dockerfile", "versions.txt"]:
            file = dockerfile / part
            if file.exists():
                (d / part).write_bytes(file.read_bytes())
        subprocess.run(["docker", "build", "-t", tag, str(d)], check=True)


def summary(rows, report, policy):
    counts = Counter(r["state"] for r in rows)
    alerts = counts["repeat"] + counts["flag"]
    incomplete = sum(
        counts[k]
        for k in [
            "control",
            "error",
            "partial",
            "unsupported",
            "unexercised",
            "unstable",
        ]
    )
    verdict = (
        "incomplete"
        if incomplete
        else "review"
        if alerts
        else "clean"
        if rows
        else "no_changes"
    )
    info = {
        "total": len(rows),
        "alerts": alerts,
        "incomplete": incomplete,
        "verdict": verdict,
        "counts": dict(counts),
    }
    write(report, {"rules": locked()["frozen_commit"], "summary": info, "tasks": rows})
    lines = [
        "## Reward Order",
        "",
        f"{len(rows)} tasks · {alerts} for review · {incomplete} inconclusive",
        "",
        "A surviving edit is a review candidate. No flag means only that these probes found none.",
        "",
        "| Task | Result | Operations |",
        "| --- | --- | --- |",
    ]
    for r in rows:
        if r["state"] == "no_flag":
            continue
        name = r["id"]
        ops = ", ".join(r.get("repeat_flags") or r.get("flags", [])) or "—"
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name) or not re.fullmatch(
            r"[A-Za-z0-9_, —-]+", ops
        ):
            raise ValueError("Unrecognized annotation data")
        lines.append(f"| `{name}` | {r['state']} | {ops} |")
        print(f"::warning title=Reward Order::{name} / {r['state']} / {ops}")
    if not alerts and not incomplete:
        lines.append("| — | No review items | — |")
    print(json.dumps(info))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            print("\n".join(lines), file=f)
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as f:
            for k in ("total", "alerts", "incomplete", "verdict"):
                print(k + "=" + str(info[k]), file=f)
            print("report=" + str(report.resolve()), file=f)
    return bool(counts["error"] or (policy == "strict" and (incomplete or alerts)))


def run(opts):
    dest = opts.out.resolve()
    dest.mkdir(exist_ok=False, parents=True)
    locked()
    rows = []
    if opts.mode == "tasks":
        paths, rows = discover(opts.workspace, opts.tasks, opts.base)
    else:
        families = ["bigcode", "unitsyn"]
        if opts.mode == "holdout-all":
            families += ["dbt", "gym"]
        inputs = opts.inputs
        if inputs is None:
            from download import download

            inputs = dest / "inputs"
            download(inputs, [r for r in locked()["tasks"] if r["family"] in families])
        paths = selected(inputs, ["bigcode", "unitsyn"])
    if paths:
        if opts.build:
            build(ROOT / "audits/graders-100", "reward-order:mutate")
        rows += batch(paths, dest / "python", opts.jobs)
    if opts.mode == "holdout-all":
        from combine import observations

        if not opts.dbt_source or not opts.gym_source:
            raise ValueError("Provide both pinned upstream trees")
        if opts.build:
            build(
                ROOT / "audits/harbor-repairs/reasoning", "reward-order:reasoning-gym"
            )
        for family, fn, src in [
            ("gym", gym, opts.gym_source),
            ("dbt", sql, opts.dbt_source),
        ]:
            group = [r for r in locked()["tasks"] if r["family"] == family]
            for r in group:
                check(inputs, r)
            (dest / family).mkdir()
            fn(group, inputs.resolve(), dest / family, src.resolve(), opts.jobs)
        rows = observations(dest)
    return summary(rows, dest / "report.json", opts.policy)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--mode", choices=["tasks", "holdout-python", "holdout-all"], default="tasks"
    )
    p.add_argument("--workspace", type=Path, default=Path.cwd())
    p.add_argument("--tasks", default="tasks")
    p.add_argument("--base", default="")
    p.add_argument("--inputs", type=Path)
    p.add_argument("--dbt-source", type=Path)
    p.add_argument("--gym-source", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--build", action="store_true")
    p.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    p.add_argument("--policy", choices=["advisory", "strict"], default="advisory")
    return p.parse_args()


if __name__ == "__main__":
    raise SystemExit(int(run(arguments())))
