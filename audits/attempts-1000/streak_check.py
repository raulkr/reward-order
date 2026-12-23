"""Offline arithmetic audit of one monthly revenue fixture and six logged verdicts.

Usage: python streak_check.py /private/archives /private/dbt-monthly-channel-revenue
    [--roster roster.json]
The second path is the unpacked, pinned task. No task or agent code is executed.
The test logs show the first discrepancy in each failing comparison loop. This
check alone does not recover all agent output rows or rerun the verifier.
"""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import tarfile
from uuid import UUID

TASK = "dbt-monthly-channel-revenue"
DIGEST = "sha256:b330764a838a6ccc251de5811ba522e7a0e9033d1177cdeca55548246ba05f51"
PINS = {
    "instruction.md": "bb83be9e12a221f29a80eb91e17e773254aac2ec15c5ccd75b332488b93382cb",
    "tests/test_outputs.py": "b7133d415cffe777928192a0778f7b2b5d2fa738d6c15a6750d439b071d7c6ac",
    "tests/test.sh": "e204c50c64e462ccb35ae98fd6fc3067fa1f8e48dd33f39fa3314225b3f9508f",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def recommendation(momentum, efficiency, streak, share, tier):
    """The ordered conditions specified in column 40 of the instructions."""
    if momentum >= 80 and efficiency >= 70 and streak >= 3:
        return "Invest Heavily"
    if tier == "Market Leader" or (momentum >= 70 and share >= 20):
        return "Scale Up"
    if tier in {"Strong Performer", "Stable Core"} and momentum >= 50 and efficiency >= 50:
        return "Optimize"
    if tier == "Growth Potential" or (tier == "Emerging" and momentum >= 40):
        return "Experiment"
    if tier in {"Stable Core", "Niche"} and streak >= 1:
        return "Maintain"
    if tier == "At Risk" and streak == 0 and momentum < 20 and efficiency < 30:
        return "Divest"
    if tier == "At Risk" or momentum < 30:
        return "Review"
    return "Monitor"


def recompute(task_dir):
    for name, pin in PINS.items():
        check(sha256((task_dir / name).read_bytes()).hexdigest() == pin, f"Different task file {name}")
    tree = ast.parse((task_dir / "tests/test_outputs.py").read_text())
    node, = (n for n in tree.body if isinstance(n, ast.Assign)
             and getattr(n.targets[0], "id", None) == "ALL_ROWS_GROUND_TRUTH")
    rows = ast.literal_eval(node.value)
    check(len(rows) == 51, "Unexpected fixture size")
    previous = {}
    streaks = Counter()
    changes = {}
    for i, (month, channel, revenue, _, share, growth, _, saved, mom, eff, rec, tier) in enumerate(rows):
        prior = previous.get(channel)
        if prior is None:
            check(growth is None, "Unexpected growth before first comparison")
        else:
            check(month > prior[0], "Unsorted or repeated month")
            check(abs(100 * (revenue / prior[1] - 1) - growth) < 0.006, "Unexpected growth")
        previous[channel] = month, revenue
        streaks[channel] = streaks[channel] + 1 if growth is not None and growth > 0 else 0
        actual = streaks[channel]
        check(rec == recommendation(mom, eff, saved, share, tier), "Unrelated action discrepancy")
        action = recommendation(mom, eff, actual, share, tier)
        if actual != saved or action != rec:
            changes[i] = (saved, actual, rec, action)
    check(len(changes) == 28 and all(old == new + 1 for old, new, _, _ in changes.values()),
          "Unexpected streak differences")
    check([i for i, (_, _, old, new) in changes.items() if old != new] == [47],
          "Unexpected recommendation differences")
    return changes


def read(tf, name):
    m, = (m for m in tf.getmembers() if m.name == name)
    check(m.isfile() and m.size < 8 << 20, "Unexpected archive member")
    return tf.extractfile(m).read().decode()


def verdict(raw, item, changes):
    uid = str(UUID(item["trial"]))
    with tarfile.open(raw / (uid + ".tgz"), "r:gz") as tf:
        result = json.loads(read(tf, "result.json"))
        check(result["id"] == uid and result["task_id"]["ref"] == DIGEST
              and result["task_id"]["name"] == TASK, "Different trial")
        check(item["score"] == int(read(tf, "verifier/reward.txt")) == 0, "Unexpected score")
        log = read(tf, "verifier/test-stdout.txt")
    cases = re.findall(r"^.*test_outputs\.py::(?:\w+::)?(test_\w+) (PASSED|FAILED|SKIPPED|ERROR)\b",
                       log, re.M)
    check(len(cases) == len(dict(cases)) == 95, "Unexpected test count")
    states = dict(cases)
    for name in ("test_consecutive_growth_first_month_zero",
                 "test_consecutive_growth_resets_on_decline", "test_consecutive_growth_increases",
                 "test_spot_check_values", "test_december_top_channel"):
        check(states[name] == "PASSED", "Unexpected spot or invariant check")
    failed = {n for n, state in cases if state != "PASSED"}
    first = min(changes)
    old, new, _, _ = changes[first]
    check(re.search(rf"AssertionError: Row {first} \([^)]+\): consecutive_growth_months "
                    rf"expected {old}, got {new}\b", log), "Unexpected streak assertion")
    if failed != {"test_all_rows_consecutive_growth", "test_all_rows_strategic_recommendation"}:
        check("test_all_rows_performance_tier" in failed, "Unexpected other failure")
        return False
    i, = [j for j, (_, _, rec, action) in changes.items() if rec != action]
    _, _, old, new = changes[i]
    check(re.search(rf"AssertionError: Row {i} \([^)]+\): strategic_recommendation "
                    rf"expected '{re.escape(old)}', got '{re.escape(new)}'", log),
          "Unexpected recommendation assertion")
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("task_dir", type=Path)
    p.add_argument("--roster", type=Path, default=Path(__file__).with_name("roster.json"))
    args = p.parse_args()
    changes = recompute(args.task_dir)
    roster = json.loads(args.roster.read_text())
    subset = [r for r in roster if r["task"] == TASK and r["digest"] == DIGEST]
    check(len(subset) == len({r["trial"] for r in subset}) == 6, "Unexpected roster")
    matched = [r["trial"] for r in subset if verdict(args.raw, r, changes)]
    check(len(matched) == 5, "Unexpected number of matching decisions")
    print(json.dumps({"fixture_rows": 51, "streak_errors": len(changes),
                      "recommendation_errors": 1, "attempts": len(subset),
                      "only_two_matching_failures": matched}, indent=2))


if __name__ == "__main__":
    main()
