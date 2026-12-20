"""Validate independent checks and attach separate human review notes to the frozen run."""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from choose import BASE, A
from fetch import PIN
from newer import PIN as EXTRA
from recheck import select, todo

URL = "https://github.com/harbor-framework/harbor-datasets/blob/" + PIN + "/datasets/"
AIDER = "https://github.com/Aider-AI/polyglot-benchmark/issues/27"
BIG = "https://github.com/harbor-framework/harbor-datasets/issues/389"


def load(p):
    return json.loads(p.read_text())


def main(root, out):
    roster = load(BASE / "sample.json")
    review = load(BASE / "review.json")
    manifests = load(BASE / "hub_matches.json")
    assert len(roster) == len({v["shape"] for v in roster.values()}) == 100
    hub = {row["id"]: row for g in manifests.values() for row in g["tasks"]}
    assert len(hub) == 100 and all(
        all(h["compared_local_files"].values()) and not h["uncompared_hub_tests"]
        for h in hub.values()
    )
    records = []
    results = []
    for key, metadata in roster.items():
        family, name = key.split("/")

        def data(label, name=name):
            f = root / label / (name + ".json")
            return load(f) if f.exists() else {}

        aid = family == A
        py = (
            name.removeprefix("polyglot_python_").replace("-", "_") + "_test.py"
            if aid
            else "test_outputs.py"
        )
        verify = URL + key + "/tests/" + py
        t = data("pass1")
        again = data("pass2")
        assert t and set(again) == set(todo(t)), name
        assert t["reference"]["reward"] == t["roundtrip"]["reward"] == 1
        flags = select(t)
        assert all(t[k] == again[k] for k in flags)
        if again:
            assert again["reference"]["reward"] == again["roundtrip"]["reward"] == 1
        extra = {
            k: data(k)
            for k in ("blank", "empty", "entry", "gaps", "gaps2", "bounds1", "bounds2")
            if data(k)
        }
        if "erase_plot" in flags:
            assert "empty" in extra and "blank" in extra
        if "offset" in flags and set(t["offset"]["events"]) & {"table_values", "array_values"}:
            assert "bounds1" in extra and extra["bounds1"] == extra["bounds2"]
            assert "gaps" in extra and extra["gaps"] == extra["gaps2"]
        if not any(r.get("events") for r in t.values()):
            assert extra["entry"]["entry_check"]["reward"] == 0
        for group in (t, again, *extra.values()):
            for v in group.values():
                assert (v.get("tests") and v["reward"] in (0, 1)) or v.get("reason") == "timeout"
                results.append(v)
        cert = data("certify")
        branch = data("branch")
        if aid:
            assert branch["baseline"]["status"] == "pass"
        for ident, v in cert.items():
            assert v["reward"] == 1 and v["newer"]["status"] == "fail"
            assert branch["variants"][ident] == {"original": "pass", "newer": v["newer"]}
            assert branch["newer_baseline"]["status"] == "pass"
        incomplete = any(v["reward"] is None for v in t.values())
        kind, note = review.get(name, ("", ""))
        status = "review" if flags else ("partial" if incomplete else "no_flag")
        if kind:
            assert flags or cert
            status = "gap"
            if kind == "chart":
                e = extra["empty"]["confirm_empty"]
                assert (
                    e["reward"] == 1
                    and e["events"]["became_empty"] > 0
                    and not e["events"].get("still_populated")
                )
            elif kind == "numeric":
                assert extra["gaps"]["missing_numbers"]["reward"] == 1
            elif kind == "path":
                assert "discard" in flags
            elif kind == "range":
                assert "offset" in flags and extra["bounds1"]["large_offset"]["reward"] == 1
            else:
                assert kind == "newer" and cert
        elif flags:
            note = "The change survived. Ordering, randomness or an internal helper could explain the result. No confirmed contract violation."
        elif incomplete:
            note = "One scalar trial timed out. Kept separate from rejected changes."
        else:
            note = "No discrepancy established with these probes. Untested behavior remains."
        source_test = (
            "https://github.com/exercism/python/blob/"
            + EXTRA
            + "/exercises/practice/"
            + name.removeprefix("polyglot_python_")
            + "/"
            + py
            if aid
            else None
        )
        row = {
            "id": name,
            "family": family,
            "shape": metadata["shape"],
            "test_sha256": metadata["test_sha256"],
            "test_methods": metadata["test_methods"],
            "hub_task_sha256": hub[name]["sha256"],
            "status": status,
            "category": kind,
            "review": note,
            "active_survivors": flags,
            "first": t,
            "repeat": again,
            "followups": extra,
            "grader": verify,
            "instruction": URL + key + "/instruction.md",
            "entrypoint": URL + key + "/tests/test.sh",
            "issue": (AIDER if aid else BIG) if kind else None,
        }
        if aid:
            row.update(operator_search=branch, certificates=cert, comparison_file=source_test)
        records.append(row)
    assert set(review) == {t["id"] for t in records if t["status"] == "gap"}
    for t in records:
        results.extend(t.get("certificates", {}).values())
    ops = [v for t in records for v in t.get("operator_search", {}).get("variants", {}).values()]
    s = {
        "graders": len(records),
        "distinct_shapes": len({r["shape"] for r in records}),
        "verified_files": sum(len(t["compared_local_files"]) for t in hub.values()),
        "by_family": dict(Counter(t["family"] for t in records)),
        "reference_tests_passed": sum(t["first"]["reference"]["tests"]["passed"] for t in records),
        "reference_and_roundtrip_pairs": len(records),
        "primary": sum(len(t["first"]) for t in records),
        "recorded_change_events": sum(
            bool(v.get("events")) for t in records for v in t["first"].values()
        ),
        "accepted_changes": sum(len(t["active_survivors"]) for t in records),
        "flagged_graders": sum(bool(t["active_survivors"]) for t in records),
        "screened_operators": len(ops),
        "operator_outcomes": dict(Counter(v["original"] for v in ops)),
        "newer_outcomes": dict(Counter(v["newer"]["status"] for v in ops if "newer" in v)),
        "statuses": dict(Counter(t["status"] for t in records)),
        "categories": dict(Counter(t["category"] for t in records if t["category"])),
        "script_attempts": len(results),
        "script_timeouts": sum(v["reward"] is None for v in results),
        "script_rewards": sum(v["reward"] is not None for v in results),
    }
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "version": "0.4.1",
        "source": PIN,
        "summary": s,
        "scope": "Controlled source mutations on selected Python tasks. Manual gap classifications. No model or population accuracy estimate.",
        "tasks": records,
    }
    (out / "results.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    flat = []
    for r in records:
        item = {
            k: r[k]
            for k in (
                "family",
                "id",
                "status",
                "category",
                "review",
                "test_methods",
                "shape",
                "test_sha256",
                "hub_task_sha256",
                "instruction",
                "grader",
                "entrypoint",
                "issue",
            )
        }
        for k in [
            "reference",
            "roundtrip",
            "error",
            "discard",
            "shorter",
            "offset",
            "reverse",
            "scalar",
            "erase_plot",
            "erase_labels",
        ]:
            item[k] = r["first"].get(k, {}).get("reward", "")
        item["active_survivors"] = " ".join(r["active_survivors"])
        item["followups"] = json.dumps(
            {k: {x: v["reward"] for x, v in d.items()} for k, d in r["followups"].items()},
            sort_keys=True,
        )
        item["repeats"] = json.dumps(
            {k: v["reward"] for k, v in r["repeat"].items()}, sort_keys=True
        )
        item["operators"] = len(r.get("operator_search", {}).get("variants", {}))
        item["certified_edit"] = " ".join(r.get("certificates", {}))
        flat.append(item)
    with (out / "results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, flat[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(flat)
    print(json.dumps(s, indent=2))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
