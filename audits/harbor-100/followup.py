"""Exploratory OfficeQA order tests and a separate, local DABstep repair experiment."""

import argparse
import concurrent.futures as cf
import json
import sys
from decimal import Decimal
from pathlib import Path

OFFICE = ["officeqa-uid0057", "officeqa-uid0101", "officeqa-uid0150"]


def check_order():
    from exercise import logs, submit

    logs.mkdir(parents=True, exist_ok=True)
    Path("/app").mkdir(exist_ok=True)
    cfg = json.loads(Path("/tests/config.json").read_text())
    value = cfg["expected_answer"].strip()
    assert value.startswith("[") and value.endswith("]")
    items = value[1:-1].split(", ")
    nums = [Decimal(i.replace(",", "")) for i in items]
    different = sum(
        abs(a - b) > Decimal("0.01") * max(abs(a), abs(b)) for a, b in zip(nums, reversed(nums))
    )
    assert different >= 2
    Path("/app/answer.txt").write_text("[" + ", ".join(reversed(items)) + "]")
    result, log = submit()
    if b"ERROR:" in log:
        raise RuntimeError("Evaluation error")
    return {
        "kind": "reverse_list",
        "reward": result,
        "positions": len(items),
        "positions_beyond_one_percent": different,
    }


def run_candidate(task):
    # Run a temporary, read-only input copy without mutating upstream or the baseline.
    import shutil

    from exercise import run

    target = Path("/tests")
    shutil.copytree("/original", target)
    scorer = target / "scorer.py"
    original = scorer.read_text()
    before = r"(\d*\.\d+|\d+\.?\d*)%?"
    after = r"([+-]?(?:\d*\.\d+|\d+\.?\d*))%?"
    assert original.count(before) == 1
    scorer.write_text(original.replace(before, after))
    return dict(kind="signed_parser_candidate", **run(task, "dabstep"))


def launch():
    from run import invoke

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    src = args.source.resolve()
    tasks = sorted((src / "dabstep").iterdir()) + [src / "officeqa" / t for t in OFFICE]
    assert len(tasks) == 23

    def check(t):
        destination = args.output / (t.parent.name + "--" + t.name + ".json")
        return invoke((t, destination), followup=True)

    with cf.ThreadPoolExecutor(4) as pool:
        ok = list(pool.map(check, tasks))
    if not all(ok):
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        family, task = sys.argv[2:]
        print(json.dumps(check_order() if family == "officeqa" else run_candidate(task)))
    else:
        launch()
