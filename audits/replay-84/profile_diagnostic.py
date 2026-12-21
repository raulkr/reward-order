"""Test the omitted dbt profile setting in one excluded attempt.

Run with HUB_DIR PRIVATE_WORK NEW_OUTPUT_DIR. The work directory must hold
raw/, overlays/ and patched/ (also produced by hosted.py for task index 2).
Only profile.json is suitable for publication. Logs stay in the private folder.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

from archives import ROOT, read
from grade import IMAGE, inventory, sha
from prepare import DATA

TRIAL = "d794925c-8ef4-465d-860b-b8a9b929f338"
TASK = "dbt-customer-cltv-forecasting"
CALL = "7a0ccb94caa29e4191503d2906edd390c23c1004b2361c246e2917900e568eae"
SETTING = "export DBT_PROFILES_DIR=/app/dbt_project"
MESSAGE = "Could not find profile named 'retail_dw_master'"


def confirm_source(archive):
    pin = next(a for a in json.loads((ROOT / "archives.json").read_text())
               if a["trial"] == TRIAL)
    if sha(archive.read_bytes()) != pin["archive_sha256"]:
        raise ValueError("Unexpected trial archive")
    with tarfile.open(archive, "r:gz") as bundle:
        trajectory = json.loads(read(bundle, "agent/trajectory.json"))
        log = read(bundle, "verifier/test-stdout.txt").decode(errors="replace")
    step, = [s for s in trajectory["steps"] if s["step_id"] == 8]
    call, = [c for c in step["tool_calls"] if c["function_name"] == "Bash" and
             sha(c["arguments"]["command"].encode()) == CALL]
    reply, = [r["content"] for r in step["observation"]["results"]
              if r["source_call_id"] == call["tool_call_id"]]
    if (SETTING not in reply.splitlines() or SETTING not in call["arguments"]["command"]
            or MESSAGE not in log):
        raise ValueError("Missing evidence for the profile setting or setup error")
    return pin["archive_sha256"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("hub", "work", "out"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    os.umask(0o077)
    task = args.hub / TASK
    patch = args.work / "patched" / (TASK + ".py")
    overlay = args.work / "overlays" / TRIAL
    archive = args.work / "raw" / TRIAL / "archive"
    digest = confirm_source(archive)
    pin = json.loads((ROOT / "provenance.json").read_text())["tasks"][TASK]
    hashes = json.loads((DATA / "results.json").read_text())["tasks"][TASK]["hashes"]
    if (inventory(overlay) != json.loads((ROOT / "overlays.json").read_text())[TRIAL]["overlay_sha256"]
            or sha((task / "tests/test.sh").read_bytes()) != hashes["tests/test.sh"]
            or sha((task / "tests/test_outputs.py").read_bytes()) != pin["baseline_sha256"]
            or sha(patch.read_bytes()) != pin["candidate_sha256"]):
        raise ValueError("Unexpected grader or project")
    args.out.mkdir(parents=True, exist_ok=False)
    logs = args.out / "private"
    # Change one variable in a throwaway copy of the offline container launcher.
    # No recorded commands or shell startup files are executed.
    old = '    prepare()\n'
    new = old + '    os.environ["DBT_PROFILES_DIR"] = "/app/dbt_project"\n'
    source = (ROOT / "inside.py").read_text()
    if source.count(old) != 1:
        raise ValueError("Unexpected launcher")
    with tempfile.TemporaryDirectory(dir=args.out) as tmp:
        parent = Path(tmp)
        runner = parent / "grade.py"
        runner.write_bytes((ROOT / "grade.py").read_bytes())
        (parent / "inside.py").write_text(source.replace(old, new))
        subprocess.run([sys.executable, runner, task, patch, overlay, logs,
                        "--archive", archive], check=True, stdout=subprocess.DEVNULL)
    results = json.loads((logs / "summary.json").read_text())
    report = {
        "trial": TRIAL, "task": TASK, "archive_sha256": digest, "image": IMAGE,
        "overlay_sha256": results["overlay_sha256"], "trajectory_step": 8,
        "diagnostic": "Post hoc check on one excluded attempt. Supply the profile directory "
                      "recorded by the agent to both graders. Keep the primary comparison unchanged.",
        "variable": "DBT_PROFILES_DIR", "matches_archived_tests": results["matches_archived_tests"],
        "included_in_score_comparison": False,
    }
    for arm in ("archived", "original", "patched"):
        fields = results[arm]
        record = {k: fields[k] for k in ("reward", "state", "passed", "failed", "errors",
                                         "skipped", "status_sha256", "error_ids")}
        if arm != "archived":
            record["tests_sha256"] = fields["tests_sha256"]
            record["missing_profile"] = MESSAGE in (logs / (arm + ".log")).read_text(errors="replace")
        else:
            record["missing_profile"] = True
        report[arm] = record
    (args.out / "profile.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    for arm in ("archived", "original", "patched"):
        print(arm, report[arm]["state"], report[arm]["errors"], report[arm]["missing_profile"])
    print("Original matches archive:", report["matches_archived_tests"])


if __name__ == "__main__":
    main()
