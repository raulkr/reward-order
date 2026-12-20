"""Compare independent passes and build the public, answer-free task records."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from bird_fetch import PIN
from fetch import SAMPLE_SHA256, hashes
from followup import OFFICE
from select_tasks import GROUPS, REV

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parents[1]))
from reward_order import check

GITHUB = f"https://github.com/harbor-framework/harbor-datasets/blob/{REV}/datasets"
HF = f"https://huggingface.co/datasets/harborframework/harbor-datasets/blob/{PIN}/datasets"
LINES = {
    "arc_agi_2": "verify.py#L27-L41",
    "dabstep": "scorer.py#L31-L39",
    "bird-bench": "evaluate.py#L32-L38",
    "officeqa": "reward.py#L303-L352",
    "spreadsheetbench-verified": "evaluate.py#L174-L189",
}
CORE = {"reference": 1, "equivalent": 1, "wrong": 0, "missing": 0}
STUDY = "https://raulkr.github.io/reward-order/harbor-100/"


def assess(r):
    """Conservative human rubric for these specific prompts, applied to measured scores."""
    k, name, s = r["boundary_kind"], r["id"], r["scores"]
    extra = r.get("followup", {})
    if any(s[key] != v for key, v in CORE.items()):
        return "control_error", "A core check changed. Review the environment and grader."
    if k == "flip_sign" and s["boundary"] == 1:
        if name == "dabstep-1433":
            return "review", "A signed merchant category code passed. Treat codes as identifiers."
        return "mismatch", "An opposite-sign fee or change earned full credit."
    if k == "reverse_order" and r["detail"]["strict_inversion"] and s["boundary"] == 1:
        return "mismatch", "The rows were returned in the opposite of the requested order."
    if extra.get("kind") == "reverse_list" and extra["reward"] == 1:
        if name == "officeqa-uid0150":
            return "review", "Reversing two values passed. Their order is implied by the question."
        return "mismatch", "Reversing an explicitly ordered list passed in a follow-up."
    if k == "boolean_cell" and s["boundary"] == 1:
        return (
            "review",
            "A JSON boolean passed as a number. The local prompt leaves cell types implicit.",
        )
    if k == "duplicate_rows" and s["boundary"] == 1:
        return (
            "policy",
            "Repeated rows passed the set-based metric. Multiplicity is a policy choice.",
        )
    if k == "clear_target" and r["detail"]["boundary"]["no_edit"]:
        return "unchanged", "No nonempty target to clear. Excluded from changed-output counts."
    if k in ("case_change", "zero_format") and s["boundary"] == 1:
        return "consistent", "A formatting change preserved full credit."
    if s["boundary"] == 0 and k in (
        "clear_target",
        "quoted_cell",
        "flip_sign",
        "omit_last",
        "reverse_order",
    ):
        return "consistent", "The altered answer was rejected."
    return "review", "Check against the task instructions."


def check_core(scores):
    spec = {"cases": {k: {"expected": v} for k, v in CORE.items()}}
    return check(spec, {k: scores[k] for k in CORE})


def analyze(src, runs):
    if (
        hashlib.sha256(json.dumps(hashes(src), sort_keys=True).encode()).hexdigest()
        != SAMPLE_SHA256
    ):
        raise ValueError("Unexpected audit input files")

    def read(folder):
        return {p.stem: json.loads(p.read_text()) for p in (runs / folder).glob("*.json")}

    a, b, f, g = map(read, ["r1", "r2", "f1", "f2"])
    tasks = {d.parent.name + "--" + d.name for d in src.glob("*/*") if d.is_dir()}
    assert len(tasks) == 100 and set(a) == set(b) == tasks
    assert (
        set(f)
        == set(g)
        == {k for k in tasks if k.startswith("dabstep--") or k.split("--")[1] in OFFICE}
    )
    if a != b or f != g:
        raise ValueError("Passes differ. Inspect the raw records before drawing conclusions.")
    rows = []
    controlled = flips = changed = 0
    for key, r in sorted(a.items()):
        family, name = r["benchmark"], r["id"]
        assert key == family + "--" + name and family in [*GROUPS, "bird-bench"]
        assert set(r["scores"]) == set(CORE) | {"boundary"}
        assert all(v in (0, 1) for v in r["scores"].values())
        controlled += check_core(r["scores"])["passed"]
        folder = src / family / name
        link = (HF if family == "bird-bench" else GITHUB) + "/" + family + "/" + name
        line = LINES[family]
        if family == "officeqa" and name not in OFFICE:
            line = "reward.py#L391-L413"
        r.update(
            instruction=link + "/instruction.md",
            grader=link + "/tests/" + line,
            test_script=link + "/tests/test.sh",
            python_sha256={
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted((folder / "tests").glob("*.py"))
            },
            repeat_scores=b[key]["scores"],
        )
        if key in f:
            u = f[key]
            assert u["benchmark"] == family and u["id"] == name
            extra = {
                k: v
                for k, v in u.items()
                if k not in ("benchmark", "id", "detail", "boundary_kind")
            }
            if family == "dabstep":
                assert u["boundary_kind"] == r["boundary_kind"]
                extra["repeat_scores"] = g[key]["scores"]
                diffs = [k for k, v in r["scores"].items() if extra["scores"][k] != v]
                changed += len(diffs)
                flips += int(
                    "boundary" in diffs
                    and r["boundary_kind"] == "flip_sign"
                    and r["scores"]["boundary"] == 1
                    and extra["scores"]["boundary"] == 0
                )
            else:
                extra["repeat_reward"] = g[key]["reward"]
            r["followup"] = extra
        if family == "spreadsheetbench-verified":
            for k, d in r["detail"].items():
                assert d["reported_conversions"] == (1 if k == "missing" else 2)
        r["status"], r["interpretation"] = assess(r)
        rows.append(r)
    counts = Counter(r["benchmark"] for r in rows)
    assert set(counts.values()) == {20}
    variants = {json.dumps(r["python_sha256"], sort_keys=True) for r in rows}
    return {
        "study": STUDY,
        "version": "0.3.0",
        "scope": "Pinned Harbor-format grader scripts. Synthetic final outputs, no agent runs. Curated families and human-reviewed expectations.",
        "sources": {"github": REV, "bird_huggingface": PIN, "inventory_sha256": SAMPLE_SHA256},
        "summary": {
            "tasks": len(rows),
            "by_benchmark": dict(counts),
            "distinct_python_file_sets": len(variants),
            "primary_per_pass": len(rows) * 5,
            "primary_passes": 2,
            "core_checks_passed_per_pass": controlled,
            "primary_scores_repeated": len(rows) * 5,
            "primary_unchanged_boundary": sum(r["status"] == "unchanged" for r in rows),
            "office_order_followups_per_pass": len(OFFICE),
            "candidate_per_pass": counts["dabstep"] * 5,
            "followup_passes": 2,
            "candidate_sign_rejections_gained": flips,
            "candidate_other_changes": changed - flips,
            "status_counts": dict(Counter(r["status"] for r in rows)),
            "primary_mismatches": sum(
                r["status"] == "mismatch" and r["benchmark"] != "officeqa" for r in rows
            ),
            "additional_mismatches": sum(
                r["status"] == "mismatch" and r["benchmark"] == "officeqa" for r in rows
            ),
        },
        "tasks": rows,
    }


def write(report, dest):
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "results.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    flat = []
    for r in report["tasks"]:
        row = {k: r[k] for k in ("benchmark", "id", "status", "interpretation", "boundary_kind")}
        row.update(r["scores"])
        row.update({"repeat_" + k: v for k, v in r["repeat_scores"].items()})
        u = r.get("followup", {})
        row.update(
            office_reverse=u.get("reward", ""), repeat_office_reverse=u.get("repeat_reward", "")
        )
        for k in (*CORE, "boundary"):
            row["candidate_" + k] = u.get("scores", {}).get(k, "")
            row["repeat_candidate_" + k] = u.get("repeat_scores", {}).get(k, "")
        row.update({k: r[k] for k in ("instruction", "grader", "test_script")})
        flat.append(row)
    with (dest / "results.csv").open("w", newline="") as out:
        w = csv.DictWriter(out, list(flat[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(flat)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for item in ("sample", "runs", "output"):
        p.add_argument(item, type=Path)
    args = p.parse_args()
    result = analyze(args.sample, args.runs)
    write(result, args.output)
    print(json.dumps(result["summary"], indent=2))
