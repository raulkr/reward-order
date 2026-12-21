"""Apply the 14 frozen scoring patches to Harbor v1, without importing upstream drift.

Usage: python3 prepare.py HUB_TASKS PINNED_GITHUB_TASKS NEW_OUTPUT_DIR

HUB_TASKS is the published data-eng-bench folder. PINNED_GITHUB_TASKS is
the tasks/ directory at the Git revision recorded in the repair study.
Every hunk must have exactly one byte-identical match in each tree. The
result on the GitHub tree must also match the original repair experiment.
Only the patched Hub verifier copies and provenance are written.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

DATA = Path(__file__).resolve().parents[1] / "harbor-repairs" / "data"
VERIFIER = "tests/test_outputs.py"


def digest(data):
    return sha256(data).hexdigest()


def check_files(folder, expected):
    for path, checksum in expected.items():
        if digest((folder / path).read_bytes()) != checksum:
            raise ValueError(f"Unexpected input at {folder / path}")


def change(task, patch):
    """Read the single unified diff hunk used by each of the 14 frozen changes."""
    old, new, header, *lines = patch.splitlines(keepends=True)
    target = f"tasks/{task}/{VERIFIER}\n".encode()
    if (old, new) != (b"--- a/" + target, b"+++ b/" + target):
        raise ValueError(f"Unexpected patch target for {task}")
    match = re.fullmatch(rb"@@ -(\d+),(\d+) \+(\d+),(\d+) @@\n", header)
    if not match or any(line[:1] not in (b" ", b"-", b"+") for line in lines):
        raise ValueError(f"Expected one unified diff hunk for {task}")
    start, old_count, new_start, new_count = map(int, match.groups())
    before = [line[1:] for line in lines if not line.startswith(b"+")]
    after = [line[1:] for line in lines if not line.startswith(b"-")]
    if start != new_start or len(before) != old_count or len(after) != new_count:
        raise ValueError(f"Inconsistent diff lengths for {task}")
    return start, b"".join(before), b"".join(after)


def apply(source, before, after):
    if source.count(before) != 1:
        raise ValueError("Expected exactly one full-context match")
    prefix, _, suffix = source.partition(before)
    if prefix and not prefix.endswith(b"\n"):
        raise ValueError("Patch would begin mid-line")
    updated = prefix + after + suffix
    compile(updated, VERIFIER, "exec")
    return prefix.count(b"\n") + 1, updated


def prepare(hub, source, output):
    records = json.loads((DATA / "results.json").read_text())
    selected = [k for k, v in records["tasks"].items() if "fixrun" in v]
    if len(selected) != 14 or "dbt-price-elasticity" in selected:
        raise ValueError("Expected the original 14 scoring changes only")
    manifest = {
        "dataset": records["dataset"],
        "dataset_sha256": records["digest"],
        "upstream_commit": records["commit"],
        "target": VERIFIER,
        "method": "One unique byte-exact full hunk per file, applied to Hub v1.0.0",
        "tasks": {},
    }
    outputs = {}
    for name in sorted(selected):
        record = records["tasks"][name]
        check_files(hub / name, record["hashes"])
        check_files(source / name, record["head_hashes"])
        patch = (DATA / "patches" / f"{name}.patch").read_bytes()
        line, before, after = change(name, patch)
        upstream = (source / name / VERIFIER).read_bytes()
        git_line, repaired = apply(upstream, before, after)
        if git_line != line or digest(repaired) != record["fixrun"]["tests"]:
            raise ValueError(f"Upstream repair differs from published evidence for {name}")
        baseline = (hub / name / VERIFIER).read_bytes()
        hub_line, candidate = apply(baseline, before, after)
        outputs[name] = candidate
        manifest["tasks"][name] = {
            "task_sha256": record["task_sha256"],
            "patch_sha256": digest(patch),
            "baseline_sha256": digest(baseline),
            "candidate_sha256": digest(candidate),
            "hub_hunk_line": hub_line,
            "upstream_hunk_line": git_line,
            "upstream_sha256": digest(upstream),
            "upstream_patched_sha256": digest(repaired),
            "upstream_files_differing_from_hub_among_checked_paths": sorted(
                path for path, value in record["head_hashes"].items()
                if value != record["hashes"][path]
            ),
        }
    output.mkdir(parents=True, exist_ok=False)
    for name, data in outputs.items():
        (output / f"{name}.py").write_bytes(data)
    (output / "provenance.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Verified and applied {len(outputs)} exact patches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hub", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    prepare(options.hub, options.source, options.output)
