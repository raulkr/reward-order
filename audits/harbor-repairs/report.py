"""Join the two raw score records, review decisions and pull requests offline."""

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parents[1] / "docs" / ROOT.name
SNOW = "https://github.com/Snowflake-Labs/data-eng-bench"
GYM = "https://github.com/open-thought/reasoning-gym"
BASE = "https://raulkr.github.io/reward-order/harbor-repairs/"
CODE = "https://github.com/raulkr/reward-order/tree/v0.5.0/audits/harbor-repairs"
FIELDS = [
    "benchmark",
    "id",
    "name",
    "status",
    "review",
    "operator",
    "reference",
    "variant",
    "corrected_reference",
    "corrected_variant",
    "main_reference",
    "main_variant",
    "fixed_reference",
    "fixed_variant",
    "method",
    "pr",
    "related_pr",
    "project_pr",
    "source",
    "instruction",
    "hub_task_sha256",
    "shape",
]


def load(path):
    return json.loads((ROOT / path).read_text())


def reason(g, prs):
    ops = {
        "words": "extra_word",
        "time": "extra_field",
        "fraction": "plus_term",
        "grid": "extra_cell",
        "gsm": "negate",
    }
    for task, r in g["tasks"].items():
        patch = r["patch"]
        op = (
            "extra_csv"
            if r["name"] == "word_sorting"
            else "opposite"
            if r["name"] == "game_of_life_halting"
            else ops.get(patch, next(iter(r["release_flags"]), "placeholder"))
        )
        assert op in r["release"]
        yield {
            "benchmark": "Reasoning Gym",
            "id": task,
            "name": r["name"],
            "status": r["status"],
            "review": r["review"],
            "operator": op,
            "reference": r["release"]["reference"],
            "variant": r["release"][op],
            "main_reference": r["main"]["reference"],
            "main_variant": r["main"][op],
            "fixed_reference": r["local"]["reference"] if patch else None,
            "fixed_variant": r["local"][op] if patch else None,
            "method": r["repair_method"],
            "pr": f"{GYM}/pull/{prs[patch]}" if patch in prs else None,
            "related_pr": r["related_pr"],
            "source": r["source"],
            "instruction": r["instruction"],
            "hub_task_sha256": r["hub_task_sha256"],
            "shape": r["release_shape"],
            "flagged": bool(r["release_flags"]),
            "evidence": r,
        }


def score(d, op):
    return d.get(op, {}).get("reward")


def engineering(s):
    for task, r in s["tasks"].items():
        hub, main, fixed = [r.get(k, {}) for k in ("hub", "mainrun", "fixrun")]
        comparison = r["follow"] if "correction" in r else hub
        op = next(
            (k for k in ("collapse", "double", "pair", "omit") if k in comparison), None
        )
        active = (
            comparison.get(op, {}).get("applied") and score(comparison, op) is not None
        )
        decision = r.get("decision")
        if not decision:
            if score(hub, "reference") != 1:
                decision = [
                    "reference",
                    "The supplied reference did not earn full credit. The mutation comparison was withheld.",
                    None,
                ]
            elif not active:
                decision = [
                    "unverified",
                    "The output change could not be verified. No inference about test coverage.",
                    None,
                ]
            elif score(hub, op) == 1:
                decision = [
                    "inconclusive",
                    "The changed table earned full credit. The selected column may not define a required key.",
                    None,
                ]
            else:
                decision = [
                    "no_flag",
                    "The verifier reduced credit for the changed table.",
                    None,
                ]
        status, review, line, *related = decision
        prefix = f"{SNOW}/blob/{s['commit']}/tasks/{task}"
        pr = s["prs"].get(task)
        yield {
            "benchmark": "Data Engineering Bench",
            "id": task,
            "name": task.removeprefix("dbt-"),
            "status": status,
            "review": review,
            "operator": op,
            "reference": score(hub, "reference"),
            "variant": score(comparison, op) if active and comparison is hub else None,
            "main_reference": score(main, "reference"),
            "main_variant": score(main, op)
            if main.get(op, {}).get("applied")
            else None,
            "fixed_reference": score(fixed, "reference"),
            "fixed_variant": score(fixed, op)
            if fixed.get(op, {}).get("applied")
            else None,
            "corrected_reference": score(comparison, "reference")
            if comparison is not hub
            else None,
            "corrected_variant": score(comparison, op)
            if comparison is not hub and active
            else None,
            "method": r.get("method", "generated") if fixed else None,
            "pr": f"{SNOW}/pull/{pr}" if pr else None,
            "related_pr": (related[0] or None) if related else None,
            "project_pr": r.get("project_pr"),
            "source": f"{prefix}/tests/test_outputs.py",
            "instruction": f"{prefix}/instruction.md" + (f"#L{line}" if line else ""),
            "hub_task_sha256": r["task_sha256"],
            "shape": r["shape"],
            "flagged": bool(
                (active and score(comparison, op) == 1) or score(hub, "reference") != 1
            ),
            "evidence": r,
        }


def assemble():
    s = load("data/results.json")
    g = load("reasoning/results.json")
    rows = [*engineering(s), *reason(g, s["prs"])]
    scores = Counter(r["status"] for r in rows)
    patched = [r for r in rows if r["method"]]
    refs = [r for r in rows if r["reference"] == 1]
    fixed = [
        r
        for r in patched
        if r["main_reference"] == r["main_variant"] == r["fixed_reference"] == 1
        and r["fixed_variant"] is not None
        and r["fixed_variant"] < 1
    ]
    metadata = {
        "total": len(rows),
        "reference_pass": len(refs),
        "paired": sum(
            r["variant"] is not None and r["status"] != "unverified" for r in refs
        ),
        "stock_reference_failures": [r["id"] for r in rows if r["reference"] != 1],
        "source_solution_replays": sum(r.get("corrected_reference") == 1 for r in rows),
        "direct_flags": sum(r["flagged"] and r["reference"] == 1 for r in rows),
        "direct_confirmed": sum(
            r["status"] == "gap" and r["reference"] == 1 for r in rows
        ),
        "direct_generated": sum(
            r["method"] == "generated" and r["reference"] == 1 for r in fixed
        ),
        "benchmark_statuses": {
            b: Counter(x["status"] for x in rows if x["benchmark"] == b)
            for b in sorted({x["benchmark"] for x in rows})
        },
        "by_benchmark": Counter(r["benchmark"] for r in rows),
        "statuses": scores,
        "confirmed": scores["gap"],
        "reviewed_flags": sum(r["flagged"] for r in rows),
        "patch_validated": len(fixed),
        "by_method": Counter(r["method"] for r in fixed),
        "proposed": sum(bool(r["pr"]) for r in rows),
        "pull_requests": sorted({r["pr"] for r in rows if r["pr"]}),
        "project_pull_requests": sorted(
            {r["project_pr"] for r in rows if r.get("project_pr")}
        ),
        "reasoning": g["summary"],
        "duration_followup": {"before": g["time_before"], "after": g["time_after"]},
    }
    return {
        "study": BASE,
        "version": "0.5.0",
        "date": "2026-12-21",
        "source": CODE,
        "scope": "Two selected Harbor packages. Verifier tests in offline containers. No agent or leaderboard runs. A flag requires review. CSV shows one example per grader. Full results are in the JSON evidence.",
        "pins": {
            x["dataset"]: {"hub_sha256": x["digest"], "github": x["commit"]}
            for x in (s, g)
        },
        "reasoning_gym_version": g["pypi"],
        "summary": metadata,
        "tasks": rows,
    }


def write(data, target):
    target.mkdir(parents=True, exist_ok=True)
    (target / "results.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    )
    with (target / "results.csv").open("w", newline="") as f:
        w = csv.DictWriter(
            f, fieldnames=FIELDS, extrasaction="ignore", lineterminator="\n"
        )
        w.writeheader()
        w.writerows(data["tasks"])
    print(json.dumps(data["summary"]))


if __name__ == "__main__":
    write(assemble(), OUT)
