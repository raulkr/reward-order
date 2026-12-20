"""Check release scores against the reviewed rubric. No network, Docker or model required."""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from reward_order import check, read

CORE = {"reference": 1, "equivalent": 1, "wrong": 0, "missing": 0}
# Only cases with an explicit reviewed interpretation enter the extra checks.
SIGNED = {
    "dabstep-" + s
    for s in ["1289", "1826", "1840", "1931", "2316", "2463", "2481", "2490", "2491", "2528"]
}
SORT = {"student_club__1405", "student_club__1456"}
LIST = {"officeqa-uid0057", "officeqa-uid0101"}


def evaluate(data, candidate=False, only=None):
    targets, observed = {}, {}
    for r in data["tasks"]:
        family, name = r["benchmark"], r["id"]
        if only and family != only:
            continue
        prefix = family + "/" + name + "/"
        source = r["followup"] if candidate and family == "dabstep" else r
        if source["scores"] != source["repeat_scores"]:
            raise ValueError("Inconsistent repeats for " + name)

        def add(key, value, want, prefix=prefix):
            label = prefix + key
            if label in observed:
                raise ValueError("Duplicate record " + label)
            targets[label] = {"expected": want}
            observed[label] = value

        for k, v in CORE.items():
            add(k, source["scores"][k], v)
        if name in SIGNED | SORT:
            add(r["boundary_kind"], source["scores"]["boundary"], 0)
        if name in LIST:
            u = r["followup"]
            if u["reward"] != u["repeat_reward"]:
                raise ValueError("Inconsistent list repeats")
            add("reverse_list", u["reward"], 0)
    return check({"cases": targets}, observed)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "data", type=Path, nargs="?", default=HERE.parents[1] / "docs/harbor-100/results.json"
    )
    p.add_argument("--gate", action="store_true", help="Exit 1 for unexpected rewards.")
    args = p.parse_args()
    data = read(args.data)
    result = evaluate(data)
    if result["checks"] != 414:
        raise ValueError("Incomplete release scorecard")
    for f in result["failures"]:
        print(f["case"], "expected", f["expected"], "received", f["actual"])
    print("Original graders:", result["passed"], "of", result["checks"], "checks passed.")
    for candidate in [False, True]:
        r = evaluate(data, candidate=candidate, only="dabstep")
        print("DABstep", "candidate" if candidate else "original", r["passed"], "of", r["checks"])
    raise SystemExit(int(args.gate and bool(result["failures"])))


if __name__ == "__main__":
    main()
