"""Run both frozen verifier versions on every recovered project, without replacing completed runs."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from grade import inventory, sha

HERE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("hub", type=Path)
    p.add_argument("workspace", type=Path)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--out", default="runs")
    p.add_argument("--ids", nargs="+")
    args = p.parse_args()
    os.umask(0o077)
    base = args.workspace
    rows = json.loads((HERE / "roster.json").read_text())
    pins = json.loads((HERE / "provenance.json").read_text())["tasks"]
    if args.ids:
        rows = [r for r in rows if r["trial"] in args.ids]
        if len(set(args.ids)) != len(rows):
            p.error("Unrecognized trial")
    out = base / args.out
    out.mkdir(parents=True, exist_ok=True)

    def run(r):
        task, uid = r["task"], r["trial"]
        overlay = base / "overlays" / uid
        dst = out / uid
        if not overlay.is_dir():
            print("No reconstruction", uid, flush=True)
            return False
        patch = base / "patched" / (task + ".py")
        if sha(patch.read_bytes()) != pins[task]["candidate_sha256"]:
            raise ValueError("Unexpected scoring change")
        src = args.hub / task
        if sha((src / "tests/test_outputs.py").read_bytes()) != pins[task]["baseline_sha256"]:
            raise ValueError("Unexpected original grader")
        if dst.exists():
            saved = json.loads((dst / "summary.json").read_text())
            if saved["overlay_sha256"] != inventory(overlay):
                raise ValueError(f"Changed overlay {uid} requires a new run folder")
            return True
        start = time.monotonic()
        print("Start", uid, task, r["agent"], flush=True)
        with (out / (uid + ".log")).open("w") as log:
            proc = subprocess.run([sys.executable, str(HERE / "grade.py"), str(src),
                                   str(patch), str(overlay), str(dst), "--archive",
                                   str(base / "raw" / uid / "archive")],
                                  stdout=log, stderr=subprocess.STDOUT)
        if proc.returncode:
            print("Process error", uid, proc.returncode, flush=True)
            return False
        result = json.loads((dst / "summary.json").read_text())
        a, b = result["original"], result["patched"]
        print("Done", uid, task, r["score"], a["reward"], b["reward"],
              a["state"], b["state"], result["matches_archived_tests"],
              round(time.monotonic() - start, 1), flush=True)
        return True

    rows.sort(key=lambda r: (r["trial"]))
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        done = sum(pool.map(run, rows))
    print("Processed", done, "of", len(rows))
    return int(done != len(rows))


if __name__ == "__main__":
    sys.exit(main())
