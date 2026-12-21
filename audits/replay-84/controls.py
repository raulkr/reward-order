"""Check the patched Hub verifiers on the earlier repair study's known examples.

Run after prepare.py, passing the same Hub, upstream and patched folders plus
a fresh working directory. Runs one network-isolated container at a time.
Only controls.json is intended for publication. The other files stay local.
"""

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from prepare import DATA, apply, change, check_files, digest


def modified_test(name, source):
    """Identify the exact test, including a nested scoring component if present."""
    patch = (DATA / "patches" / (name + ".patch")).read_bytes()
    _, before, after = change(name, patch)
    first, code = apply(source.read_bytes(), before, after)
    added = set()
    lineno = first
    for line in patch.splitlines()[3:]:
        if line.startswith(b"+"):
            added.add(lineno)
        if not line.startswith(b"-"):
            lineno += 1
    (changed,) = [
        node.name
        for node in ast.walk(ast.parse(code))
        if isinstance(node, ast.FunctionDef)
        and any(node.lineno <= i <= node.end_lineno for i in added)
    ]
    return changed


def report(records, provenance, names, out):
    """Keep the observed scores even if the planned comparison fails."""
    tasks = {}
    for name in names:
        row = records["tasks"][name]
        stage = "follow" if "correction" in row else "hub"
        sample = row[stage]
        (op,) = [op for op in ("collapse", "pair", "double") if op in sample]
        case = json.loads((out / "runs" / f"{name}.json").read_text())
        log = (out / "runs" / f"{name}.log").read_text()
        failed = re.findall(
            r"^FAILED \S*test_outputs\.py::([A-Za-z0-9_:]+)", log, re.MULTILINE
        )
        components = re.findall(r"^FAIL: (component_\w+):", log, re.MULTILINE)
        expected = modified_test(name, out / "tasks" / name / "tests/test_outputs.py")
        matched_failure = (
            expected in [f.rsplit("::", 1)[-1] for f in failed] + components
        )
        edited = case.get(op, {})
        ref = case.get("reference", {})
        sha = provenance["tasks"][name]
        clean = (
            case["exit"] == 0
            and case.get("solve") == 0
            and case.get("tests") == sha["candidate_sha256"]
            and sample.get("tests") == sha["baseline_sha256"]
        )
        checks = {
            "matched_inputs": (
                clean
                and all(
                    sample[k] == case.get(k)
                    for k in ("model", "key", "before", "sql_sha256")
                )
                and sample[op]["after"] == edited.get("after")
                and sample[op]["applied"] is True
                and edited.get("applied") is True
            ),
            "kept_reference": (
                clean
                and ref.get("reward") == sample["reference"]["reward"] == 1
                and ref.get("failed") == ref.get("errors") == 0
                and ref.get("passed", 0) > 0
            ),
            "rejected_edit": (
                clean
                and sample[op]["reward"] == 1
                and edited.get("reward") == 0
                and edited.get("errors") == 0
                and edited.get("failed") == 1
                and matched_failure
            ),
        }
        checks["passed"] = all(checks.values())
        tasks[name] = {
            "recorded_stage": stage,
            "reference_source": "pinned upstream" if stage == "follow" else "Hub v1",
            "solve_sh_sha256": digest(
                (out / "tasks" / name / "solution/solve.sh").read_bytes()
            ),
            "edit": op,
            "baseline": {
                k: sample[k]
                for k in (
                    "tests",
                    "model",
                    "key",
                    "sql_sha256",
                    "before",
                    "reference",
                    op,
                )
            },
            "candidate": case,
            "expected_failure": expected,
            "observed_failed_tests": failed,
            "observed_failed_components": components,
            "checks": checks,
        }
    summary = {"total": len(tasks)}
    for key in ("matched_inputs", "kept_reference", "rejected_edit", "passed"):
        summary[key] = sum(row["checks"][key] for row in tasks.values())
    result = {
        "dataset_sha256": records["digest"],
        "upstream_commit": records["commit"],
        "baseline_source": "https://github.com/raulkr/reward-order/blob/v0.5.0/audits/harbor-repairs/data/results.json",
        "baseline_source_sha256": digest((DATA / "results.json").read_bytes()),
        "method": (
            "One deliberate edit per task. Recorded Hub baseline and new candidate runs. "
            "The two follow cases use corrected reference scripts with Hub tests. "
            "Input matching checks the selected SQL digest and measured table properties. "
            "A rejection must fail the modified test or scoring component. "
            "No agent attempts are included."
        ),
        "summary": summary,
        "tasks": tasks,
    }
    (out / "controls.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(summary))
    return summary


def grade(hub, upstream, patched, out):
    records = json.loads((DATA / "results.json").read_text())
    provenance = json.loads((patched / "provenance.json").read_text())
    names = sorted(name for name, row in records["tasks"].items() if "fixrun" in row)
    if len(names) != 14 or names != sorted(provenance["tasks"]):
        raise ValueError("Expected all 14 scoring patches")
    out.mkdir(parents=True, exist_ok=False)
    inputs = out / "tasks"
    pool = out / "pool.json"
    pool.write_text(json.dumps([records["tasks"][name] for name in names]))
    for name in names:
        row = records["tasks"][name]
        check_files(hub / name, row["hashes"])
        check_files(upstream / name, row["head_hashes"])
        _, before, after = change(
            name, (DATA / "patches" / (name + ".patch")).read_bytes()
        )
        _, expected = apply(
            (hub / name / "tests/test_outputs.py").read_bytes(), before, after
        )
        if (patched / (name + ".py")).read_bytes() != expected:
            raise ValueError(f"Unexpected patch for {name}")
        task = inputs / name
        shutil.copytree(hub / name, task)
        if "correction" in row:
            shutil.copyfile(
                upstream / name / "solution/solve.sh", task / "solution/solve.sh"
            )
        sample = row["follow" if "correction" in row else "hub"]
        (op,) = [op for op in ("collapse", "pair", "double") if op in sample]
        subprocess.run(
            [
                sys.executable,
                str(DATA / "run.py"),
                str(pool),
                str(inputs),
                str(out / "runs"),
                "--workers",
                "1",
                "--tasks",
                name,
                "--model",
                sample["model"],
                "--edit",
                op,
                "--patches",
                str(patched),
            ],
            check=True,
        )
    return report(records, provenance, names, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("hub", "upstream", "patched", "out"):
        parser.add_argument(path, type=Path)
    summary = grade(**vars(parser.parse_args()))
    if summary["passed"] != summary["total"]:
        raise SystemExit("See controls.json for unsuccessful comparisons")
