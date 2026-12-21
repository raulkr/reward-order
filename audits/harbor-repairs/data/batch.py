"""Generate paired candidate fixes for observed, rewarded key collisions.

Usage from the audit work directory:
python keywork/batch.py trial local/data-eng-bench snow/tasks proposals

Review the output before use. Each generated test_outputs.py is written to a
separate folder for replay, leaving both source trees unchanged.
"""

import argparse
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json
import re

from grain import propose


def accepted_keys(record):
    before = record.get("before", {})
    n = before.get("rows", 0)
    if not (
        record.get("exit") == record.get("solve") == 0
        and record.get("reference", {}).get("reward") == 1
        and n > 1
        and before.get("distinct") == n
        and record.get("key")
    ):
        return []
    accepted = []
    for op in ("collapse", "pair"):
        obs = record.get(op, {})
        if (
            obs.get("applied") is True
            and obs.get("exit") == 0
            and obs.get("reward") == 1
            and obs["after"]
            == {"rows": n, "distinct": 1 if op == "collapse" else n - 1}
        ):
            accepted.append(op)
    return accepted


def accepted_copy(row):
    """An observed additional copy of an output row, independent of chosen column."""
    n = row.get("before", {}).get("rows", 0)
    result = row.get("double", {})
    return (
        row.get("exit") == row.get("solve") == 0
        and row.get("reference", {}).get("reward") == 1
        and n > 0
        and result.get("applied") is True
        and result.get("exit") == 0
        and result.get("reward") == 1
        and result["after"]["rows"] == n + 1
    )


def paired(row, hub, git, out, duplicate=False):
    name, model, key = row["id"], row["model"], row["key"]
    if not re.fullmatch(r"[a-z0-9_-]+", name):
        raise ValueError("Unsupported task identifier")
    if (
        sha256((hub / name / "tests/test_outputs.py").read_bytes()).hexdigest()
        != row["tests"]
    ):
        raise ValueError("Verifier digest mismatch")
    entries = {}
    for label, folder in [("hub", hub), ("git", git)]:
        grain, src, patch = propose(folder / name, model, None if duplicate else key)
        if not duplicate and grain.keys != (key.lower(),):
            raise ValueError("Need a single-column key")
        entries[label] = (grain, src, patch)
    if entries["hub"][0].keys != entries["git"][0].keys:
        raise ValueError("Verifier versions differ in the declared grouping")
    report = {}
    for label, (grain, src, patch) in entries.items():
        path = out / label / (name + ".py")
        if path.exists() and path.read_text() != patch:
            raise ValueError(f"Refusing to replace {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(patch)
        report[label] = {
            "grain": asdict(grain),
            "before": sha256(src.encode()).hexdigest(),
            "after": sha256(patch.encode()).hexdigest(),
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for dest in ("observations", "hub", "git", "output"):
        parser.add_argument(dest, type=Path)
    parser.add_argument(
        "--double", action="store_true", help="Use exact row-copy observations"
    )
    args = parser.parse_args()
    proposals = {}
    for path in sorted(args.observations.glob("*.json")):
        record = json.loads(path.read_text())
        if args.double:
            edits = ["double"] if accepted_copy(record) else []
        else:
            edits = accepted_keys(record)
        if not edits:
            continue
        try:
            proposal = paired(record, args.hub, args.git, args.output, args.double)
        except ValueError as err:
            proposal = {"review": str(err)}
        proposals[record["id"]] = {"edits": edits, **proposal}
    print(json.dumps(proposals, indent=2))


if __name__ == "__main__":
    main()
