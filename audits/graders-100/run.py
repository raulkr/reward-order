"""Run the generic mutation battery against the frozen set of graders."""

import argparse
import concurrent.futures as cf
import json
import subprocess
import time
from pathlib import Path

from choose import BASE, fingerprint


def invoke(row):
    d, output, modes = row
    start = time.monotonic()
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--memory",
        "1350m",
        "--cpus",
        "1.5",
        "--pids-limit",
        "175",
        "-e",
        "PYTHONPATH=/workspace:/probe",
        "-v",
        str(d) + ":/inputs:ro",
        "-v",
        str(BASE) + ":/probe:ro",
        "reward-order:mutate",
        "python",
        "/probe/probe.py",
        *modes,
    ]
    r = subprocess.run(cmd, text=True, capture_output=True, check=False)
    if r.returncode:
        print("ERROR", d.name, r.stderr[-240:], flush=True)
        return False
    results = json.loads(r.stdout)
    output.write_text(json.dumps(results, sort_keys=True) + "\n")
    print(
        d.name,
        round(time.monotonic() - start, 1),
        {
            k: v["reward"]
            for k, v in results.items()
            if k in ("reference", "roundtrip", "error") or (v.get("events") and v["reward"] == 1)
        },
        flush=True,
    )
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("-j", type=int, default=4, choices=range(1, 7))
    p.add_argument("--only", nargs="+")
    p.add_argument("--modes", nargs="+")
    args = p.parse_args()
    roster = json.loads((BASE / "sample.json").read_text())
    queue = []
    args.output.mkdir(exist_ok=True, parents=True)
    for name, v in roster.items():
        d = (args.directory / name).resolve()
        if args.only and d.name not in args.only:
            continue
        assert fingerprint(d) == (v["shape"], v["test_methods"], v["test_sha256"])
        queue.append((d, args.output / (d.name + ".json"), args.modes or []))
    if not queue:
        raise ValueError("Nothing selected")
    with cf.ThreadPoolExecutor(args.j) as pool:
        ok = list(pool.map(invoke, queue))
    if not all(ok):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
