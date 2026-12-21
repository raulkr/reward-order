"""Create a compact, static, auditable report from public workflow outputs."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from archives import ROOT
from grade import IMAGE

VERSION = "0.7.0"
SITE = "https://raulkr.github.io/reward-order/replay-84/"
AGENTS = {"jitto-build": "Jitto Build · Opus 5.5", "data-agent": "data-agent · DeepSeek Flash"}


def read(path):
    return json.loads(path.read_text())


def classify(record):
    base, patch = record["original"], record["patched"]
    if any(r["state"] != "scored" for r in [record["archived"], base, patch]):
        return "execution_error"
    if not record["matches_archived_tests"] or record["score"] != base["reward"]:
        return "baseline_mismatch"
    if base["reward"] != patch["reward"]:
        return "lost" if base["reward"] else "gained"
    return "pass" if base["reward"] else "fail"


def summarize(rows):
    counts = Counter(row["outcome"] for row in rows)
    paired = [r for r in rows if r["outcome"] in ("pass", "fail", "lost", "gained")]
    passes = {r["task"] for r in paired if r["original"]["reward"]}
    fields = {
        "tasks_with_pass": len(passes),
        "tasks_without_pass": len({r["task"] for r in paired} - passes),
        "project_files": sum(r["files"] for r in rows),
        "added_tests_on_rejections": sum(r["added_tests"] for r in paired if not r["original"]["reward"]),
        "selected": len(rows),
        "archived_passes": sum(r["score"] for r in rows),
        "reward_reproduced": sum(r["score"] == r["original"]["reward"] for r in rows),
        "test_vector_reproduced": sum(r["matches_archived_tests"] for r in rows),
        "comparable": len(paired),
        "original_passes": sum(r["original"]["reward"] for r in paired),
        "patched_passes": sum(r["patched"]["reward"] for r in paired),
        "changed": counts["lost"] + counts["gained"],
        "newly_rejected": counts["lost"], "newly_accepted": counts["gained"],
        "unchanged_pass": counts["pass"], "unchanged_fail": counts["fail"],
        "execution_error": counts["execution_error"],
        "baseline_mismatch": counts["baseline_mismatch"],
        "trials_with_new_failures": sum(bool(r["new_failures"]) for r in paired),
        "different_failure_sites": sum(r["failure_sites"]["patched_sites_match"] is False
                                       for r in paired),
        "unresolved_failure_sites": sum(r["failure_sites"]["patched_sites_match"] is None
                                        for r in paired),
        "added_test_cases": sum(r["added_tests"] for r in paired),
    }
    return fields


def collect(observations):
    pins = read(ROOT / "provenance.json")["tasks"]
    projects = read(ROOT / "overlays.json")
    archives = {a["trial"]: a for a in read(ROOT / "archives.json")}
    results = []
    for row in sorted(read(ROOT / "roster.json"), key=lambda r: (r["task"], r["agent"], r["trial"])):
        uid = row["trial"]
        obs = observations[uid]
        assert row["task"] == obs["task"]
        assert obs["overlay_sha256"] == projects[uid]["overlay_sha256"]
        assert obs["archived"]["reward"] == row["score"]
        assert obs["original"]["tests_sha256"] == pins[row["task"]]["baseline_sha256"]
        assert obs["patched"]["tests_sha256"] == pins[row["task"]]["candidate_sha256"]
        item = {**row, **obs, "snapshot": archives[uid]["snapshot"],
                "archive_sha256": archives[uid]["archive_sha256"],
                "method": projects[uid]["method"], "files": projects[uid]["files"],
                "source": "https://hub.harborframework.com/jobs/" + row["job"]}
        item["outcome"] = classify(item)
        results.append(item)
    return results


def csv_rows(rows):
    for row in rows:
        result = {k: row[k] for k in ("trial", "task", "agent", "outcome", "score", "method",
                                      "files", "matches_archived_tests", "added_tests")}
        for side in ("archived", "original", "patched"):
            for key in ("reward", "state", "passed", "failed", "errors", "skipped", "status_sha256"):
                result[side + "_" + key] = row[side][key]
        for key in ("historical_sites_match", "patched_sites_match"):
            result[key] = row["failure_sites"][key]
        result["new_failures"] = " | ".join(row["new_failures"])
        for k in ("source", "digest", "overlay_sha256", "archive_sha256"):
            result[k] = row[k]
        yield result


def write_csv(rows, dest):
    table = list(csv_rows(rows))
    with dest.open("w", newline="") as f:
        writer = csv.DictWriter(f, list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)


def load_parts(folder):
    records = {}
    for part in sorted(folder.glob("task-*/observations.json")):
        payload = read(part)
        assert len(payload) == 6 and not set(payload).intersection(records)
        records.update(payload)
    if len(records) != 84:
        raise ValueError(f"Expected 84 trial records, got {len(records)}")
    return records


def crosscheck(rows, local):
    """Compare an independent local run when available. Never replace the workflow outcome."""
    import components
    pins = read(ROOT / "provenance.json")["tasks"]
    repeated = []
    for row in rows:
        uid = row["trial"]
        folder = local / "runs" / uid
        if not (folder / "summary.json").is_file():
            continue
        obs = read(folder / "summary.json")
        assert obs["overlay_sha256"] == row["overlay_sha256"]
        site = components.check(local / "raw" / uid / "archive", folder, pins[row["task"]])
        record = {"trial": uid, "same_sites": all(site.get(k) == row["failure_sites"].get(k)
                                                 for k in ("original", "patched"))}
        for side in ("original", "patched"):
            record[side] = {k: obs[side][k] for k in (
                "reward", "status_sha256", "tests_sha256", "state")}
            record[side + "_same"] = all(v == row[side][k] for k, v in record[side].items())
        repeated.append(record)
    return repeated


def report(parts, controls, output, local=None, ordered=None, profile=None):
    rows = collect(load_parts(parts))
    control = read(controls)
    data = {
        "version": VERSION, "date": "2026-12-21", "url": SITE,
        "workflow": "https://github.com/raulkr/reward-order/actions/runs/50772176030",
        "analysis": "https://github.com/raulkr/reward-order/tree/v0.7.0/audits/replay-84",
        "protocol": "https://github.com/raulkr/reward-order/blob/40d1233/audits/replay-84/PROTOCOL.md",
        "patches": "https://github.com/Snowflake-Labs/data-eng-bench/pull/28",
        "dataset_sha256": read(ROOT / "provenance.json")["dataset_sha256"], "image": IMAGE,
        "scope": "All six available attempts per task from two selected submissions. "
                 "Reconstructed project files, no final workspace snapshots. Raw Hub rewards. "
                 "Each paired score tests the same project against two frozen verifiers. "
                 "No independent correctness labels, training run or leaderboard update.",
        "summary": summarize(rows),
        "agents": {key: {**summarize([r for r in rows if r["agent"] == key]), "label": label}
                   for key, label in AGENTS.items()},
        "tasks": {task: summarize([r for r in rows if r["task"] == task])
                  for task in sorted({r["task"] for r in rows})},
        "automation": {
            "archive_count": len(rows),
            "recovery_methods": dict(Counter(r["method"] for r in rows)),
            "usable_workspace_snapshots": sum(r["snapshot"] not in ("absent", "empty") for r in rows),
            "workflow_grader_runs": 2 * len(rows),
            "workflow_commit": "ac7ce6bb120d023848ca8638addf31493e0723c0",
            "agent_inference_calls": 0,
            "limits": "Two reviewed adapters, prebuilds for two tasks and one standalone dependency. "
                      "Scripted file edits required review. Changes to shell state can be lost.",
        },
        "controls": control["summary"],
        "control_interpretation": {
            "edited_references_losing_credit": sum(
                c["baseline"][c["edit"]]["reward"] == 1 and c["candidate"][c["edit"]]["reward"] == 0
                for c in control["tasks"].values()),
            "isolated_rejections": control["summary"]["rejected_edit"],
            "definition": "The strict rejected_edit field requires a failure of the modified check "
                          "with exactly one failed test. See ordered-duplicate.json for a separate repeat.",
            "evidence": SITE + "controls.json",
        },
        "controls_sha256": hashlib.sha256(controls.read_bytes()).hexdigest(),
        "trials": rows,
    }
    if local:
        data["local_crosscheck"] = crosscheck(rows, local)
    output.mkdir(exist_ok=True, parents=True)
    for source, name in ((ordered, "ordered-duplicate.json"), (profile, "profile.json")):
        if source:
            (output / name).write_bytes(source.read_bytes())
            data.setdefault("diagnostics_sha256", {})[name] = hashlib.sha256(source.read_bytes()).hexdigest()
    (output / "results.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    write_csv(rows, output / "results.csv")
    if (output / "controls.json").resolve() != controls.resolve():
        (output / "controls.json").write_bytes(controls.read_bytes())
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("parts", "controls", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--local", type=Path)
    parser.add_argument("--ordered", type=Path)
    parser.add_argument("--profile", type=Path)
    report(**vars(parser.parse_args()))
