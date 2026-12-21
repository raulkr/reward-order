"""Rebuild the scorecard from measured records and a separate editorial review."""

import argparse
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
from collections import Counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DOCS = ROOT / "docs"
DEST = DOCS / "holdout-100"
sys.path.insert(0, str(ROOT / "integration"))
from pinned import locked, read, sha, write
from combine import observations, dbt, reasoning
from python_run import classify
from python_adapter import _checked, _recheck

RUN = "https://github.com/raulkr/reward-order/actions/runs/50758640565"
DATA_RUN = "https://github.com/raulkr/reward-order/actions/runs/50759752026"
ROSTER = "https://github.com/raulkr/reward-order/commit/d6500fd5b2caec6181d5cb700c79ef742cc3ab98"
META = {"decision", "review", "hash", "shape", "source", "hosted_match"}
KEYS = [
    "id",
    "family",
    "decision",
    "state",
    "reference",
    "attempts",
    "flags",
    "repair",
    "hosted_match",
    "review",
    "source",
    "hash",
    "shape",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def previous(plan):
    old = set(read(ROOT / "audits/terminal-bench-4.1/results.json")["tasks"])
    bodies = set()
    for name in ["graders-100", "harbor-100", "harbor-repairs"]:
        for row in read(DOCS / name / "results.json")["tasks"]:
            old.add(row["id"])
            if row.get("shape"):
                bodies.add(row["shape"])
    require(len(old) == 310, "Previous inventory")
    require(not old.intersection(t["id"] for t in plan["tasks"]), "Reused ID")
    require(
        not bodies.intersection(t["shape"] for t in plan["tasks"]), "Reused fingerprint"
    )


def validate(t, r, tmp):
    key = t["id"]
    require(r["id"] == key and r["family"] == t["family"], key)
    if t["family"] == "dbt":
        write(tmp / "observed" / (key + ".json"), r["observed"])
        write(tmp / "changes.json", {key: r["proposal"]})
        require(dict(family="dbt", **dbt(tmp, t)) == r, key)
        return
    if t["family"] == "gym":
        for name, part in [("release", "release"), ("main", "upstream")]:
            obj = r[part]
            require(obj["shape"] == t["gym"][name]["body"], key)
            write(tmp / (name + ".json"), {key: obj})
        write(tmp / "changes.json", [])
        require(dict(family="gym", **reasoning(tmp, t)) == r, key)
        return
    a, b, c = r["first"], r["second"], r["followups"]
    flags, modes = _recheck(a)
    _checked(json.dumps(a), [])
    require(r["flags"] == flags and set(b) == set(modes), key)
    if b:
        _checked(json.dumps(b), modes)
    require(r["repeat_flags"] == [f for f in flags if f in _recheck(b)[0]], key)
    for k in ["reference", "roundtrip"]:
        require(r[k] == a[k]["reward"], key)
    for m, group in c.items():
        for score in group:
            _checked(json.dumps({m: score}), [m])
    records = [*a.values(), *b.values(), *(v for seq in c.values() for v in seq)]
    require(
        r["attempts"] == len(records)
        and r["partial"] == any(v["reward"] is None for v in records),
        key,
    )
    require(r["state"] == classify(r) and r["repair"] == "unsupported", key)


def counts(rows):
    return dict(
        total=len(rows),
        reference_pass=sum(r["reference"] == 1 for r in rows),
        attempts=sum(r["attempts"] for r in rows),
        alerts=sum(r["state"] in ["repeat", "flag"] for r in rows),
        completed=sum(r["decision"] != "incomplete" for r in rows),
        confirmed=sum(r["decision"] == "confirmed" for r in rows),
        outcomes=dict(Counter(r["decision"] for r in rows)),
        repairs=dict(Counter(r["repair"] for r in rows)),
        routed_flags=sum(
            r["state"] == "flag" and r["repair"] != "unsupported" for r in rows
        ),
        proposed=sum(r["repair"] in ["candidate", "validated"] for r in rows),
        validated=sum(r["repair"] == "validated" for r in rows),
    )


def build(raw, hosted, data):
    require(
        sha(HERE / "plan.json")
        == "078da20c8622c5281bf1f4d1e9ae5eb7d1225511de646bebe4978310bab429a3",
        "Roster changed",
    )
    require(
        sha(HERE / "PROTOCOL.md")
        == "b3a22a7a404c0ad7671ad31d68fbee88984281e8f4b147e145cb0c5cf8cf241b",
        "Protocol changed",
    )
    plan = locked()
    previous(plan)
    review = read(HERE / "review.json")
    host = read(hosted)
    require(host["rules"] == plan["frozen_commit"], "Hosted version")
    linux = {r["id"]: r for r in host["tasks"]}
    needed = {t["id"] for t in plan["tasks"] if t["family"] in ["bigcode", "unitsyn"]}
    require(
        len(raw) == 100 and len(host["tasks"]) == 77 and set(linux) == needed,
        "Roster size or ID",
    )
    require(
        Counter(x["state"] for x in linux.values()) == host["summary"]["counts"],
        "Hosted summary",
    )
    for k, row in linux.items():
        require(row["state"] == classify(row), k)
    arm = read(data)
    require(arm["rules"] == plan["frozen_commit"], "Data replay version")
    expected = {t["id"] for t in plan["tasks"] if t["family"] in ["dbt", "gym"]}
    other = {r["id"]: r for r in arm["tasks"]}
    require(len(arm["tasks"]) == 23 and set(other) == expected, "Data replay inventory")
    require(
        Counter(x["state"] for x in other.values()) == arm["summary"]["counts"],
        "Data replay summary",
    )
    result = []
    with tempfile.TemporaryDirectory() as dest:
        for t, r in zip(plan["tasks"], raw):
            k = t["id"]
            validate(t, r, Path(dest))
            if r["state"] == "no_flag":
                decision = "clear"
                note = {
                    "dbt": "The edited output materialized and lost full credit.",
                    "gym": "No edit triggered the frozen scoring rule on the published release.",
                }.get(
                    t["family"],
                    "Both controls passed. No observed return change earned full credit.",
                )
            else:
                decision, note = review.pop(k)
                require(
                    decision
                    in {"confirmed", "allowed", "uncertain", "format", "incomplete"}
                    and bool(note),
                    k,
                )
                require(
                    (r["state"] in ("flag", "repeat"))
                    == (decision in ["confirmed", "uncertain", "format", "allowed"]),
                    k,
                )
            org = plan["datasets"][t["family"]][0].split("/")[0]
            matched = (
                linux[k]
                == {a: b for a, b in r.items() if a not in ("family", "repair")}
                if k in linux
                else other[k] == r
            )
            result.append(
                dict(
                    **r,
                    decision=decision,
                    review=note,
                    hosted_match=matched,
                    hash=t["task_sha256"],
                    shape=t["shape"],
                    source=f"https://hub.harborframework.com/orgs/{org}/tasks/{k}",
                )
            )
    require(not review, "Unused decisions")
    stats = counts(result)
    stats.update(
        hosted_matches=sum(r["hosted_match"] is True for r in result),
        hosted_total=len(linux) + len(other),
        hosted_python_matches=sum(
            r["hosted_match"] for r in result if r["id"] in linux
        ),
        hosted_data_matches=sum(r["hosted_match"] for r in result if r["id"] in other),
        hosted_data_url=DATA_RUN,
        hosted_data_sha256=sha(data),
        hosted_state_matches=sum(
            (other | linux)[r["id"]]["state"] == r["state"] for r in result
        ),
        hosted_discrepancies=[r["id"] for r in result if not r["hosted_match"]],
        hosted_url=RUN,
        hosted_sha256=sha(hosted),
        rules_files=len(plan["rules"]),
        files=sum(len(r["files"]) for r in plan["tasks"]),
        families={
            k: counts([r for r in result if r["family"] == k]) for k in plan["datasets"]
        },
    )
    return dict(
        version="0.6.0",
        date="2026-12-21",
        roster=ROSTER,
        plan_sha256=sha(HERE / "plan.json"),
        rules=plan["frozen_commit"],
        datasets=plan["datasets"],
        source_revisions=plan["sources"],
        scope="Selected verifier runs with supplied solutions. Counts include controls and follow-ups. Hosted replay is counted separately. Decisions include manual review.",
        summary=stats,
        tasks=result,
    )


def table(result):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(
        buf, fieldnames=KEYS, lineterminator="\n", extrasaction="ignore"
    )
    writer.writeheader()
    for r in result["tasks"]:
        writer.writerow({**r, "flags": ",".join(r["flags"])})
    return buf.getvalue()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--observations",
        type=Path,
        help="Raw successful runner directories for all four families",
    )
    p.add_argument("--data", type=Path, default=DEST / "hosted-data.json")
    p.add_argument("--hosted", type=Path, default=DEST / "hosted.json")
    p.add_argument(
        "--destination", type=Path, help="Regenerate public data in this directory"
    )
    opts = p.parse_args()
    if opts.observations:
        raw = observations(opts.observations)
    else:
        raw = [
            {a: b for a, b in r.items() if a not in META}
            for r in read(DEST / "results.json")["tasks"]
        ]
    result = build(raw, opts.hosted, opts.data)
    if opts.destination:
        out = opts.destination
        write(out / "results.json", result)
        (out / "results.csv").write_bytes(table(result).encode())
        (out / "hosted.json").write_bytes(opts.hosted.read_bytes())
        (out / "hosted-data.json").write_bytes(opts.data.read_bytes())
    else:
        require(result == read(DEST / "results.json"), "JSON mismatch")
        require(
            table(result).encode() == (DEST / "results.csv").read_bytes(),
            "CSV mismatch",
        )
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
