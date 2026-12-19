"""Run inside a disposable offline Docker container only. Emits no flight plan."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

task = Path("/src/tasks/cargo-flight-dispatch")
app = Path("/app")
logs = Path("/logs/verifier")
output = Path("/output/flight_plan.json")
for directory in (app, logs, output.parent):
    directory.mkdir(parents=True, exist_ok=True)
if not Path("/tests/test_outputs.py").is_file():
    shutil.copytree(task / "tests", "/tests", dirs_exist_ok=True)
if not (app / "data").exists():
    shutil.copytree(task / "tests/data", app / "data")
for module in ("navigation.py", "dispatch.py", "aircraft.py"):
    shutil.copyfile(task / "environment" / module, app / module)
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
subprocess.run(["bash", str(task / "solution/solve.sh")], cwd=app,
               check=True, stdout=subprocess.DEVNULL)

# Candidate variants only. No verifier source or test data is changed.
entrypoint = app / "dispatch.py"
base = entrypoint.read_text()
manifest = json.loads((app / "data/manifest.json").read_text())["items"]
total = sum(item["weight_lbs"] for item in manifest)
results = {}
for variant, change in {
    "reference": "",
    "incorrect_total": "s['total_cargo_lbs'] += 1",
    "stale_cargo": "for leg in p['legs']: leg['cargo_on_board_lbs'] = s['total_cargo_lbs']",
}.items():
    extra = ""
    if change:
        extra = f"""
if __name__ == '__main__':
    import sys
    out = Path(sys.argv[sys.argv.index('--output') + 1])
    p = json.loads(out.read_text())
    s = p['summary']
    {change}
    out.write_text(json.dumps(p))
"""
    entrypoint.write_text(base + extra)
    run = subprocess.run(["bash", "/tests/test.sh"], cwd=app,
                         capture_output=True, text=True, timeout=150)
    if run.returncode or not (logs / "reward.txt").exists():
        raise RuntimeError((run.stdout + run.stderr)[-1200:])
    tests = json.loads((logs / "ctrf.json").read_text())["results"]["tests"]
    plan = json.loads(output.read_text())
    # Independent invariant: before each leg only undelivered cargo remains.
    delivered = set()
    wrong = 0
    for leg in plan["legs"]:
        expected = sum(i["weight_lbs"] for i in manifest if i["destination"] not in delivered)
        wrong += leg["cargo_on_board_lbs"] != expected
        delivered.add(leg["to"])
    results[variant] = {
        "reward": float((logs / "reward.txt").read_text()),
        "tests": len(tests),
        "passed": sum(t["status"] == "passed" for t in tests),
        "failed": [t["name"] for t in tests if t["status"] == "failed"],
        "legs": len(plan["legs"]),
        "wrong_leg_loads": wrong,
        "total_correct": plan["summary"]["total_cargo_lbs"] == total,
    }
print(json.dumps(results, sort_keys=True))
