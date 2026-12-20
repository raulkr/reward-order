"""Compare local instruction and verifier files to pinned public Harbor Hub manifests.

Usage: python3 hub_compare.py SAMPLE [TASKS.txt] > hub_matches.json
SAMPLE/<family>/<task>/ must contain instruction.md and tests/test.sh.
Optional TASKS.txt lists one family/task per line. By default inspect every task
directory containing tests/test.sh in SAMPLE. Requires Python 3.10+ and curl.
No credentials or task answers are sent. Only public metadata is requested.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://api.harborframework.com/functions/v1/api/v1/packages"
HEADER = "Harbor-API-Version: 2026-12-07.websocket-trial-summary-relay-url-leaderboards"
DATASETS = {
    "aider_polyglot": [
        "aider/aider-polyglot",
        "01e28d85e46beae5b7e29a29f57cb49d882b5486583d52cec4ee5bf3540a1c84",
    ],
    "bigcodebench_hard_complete": [
        "bigcode/bigcodebench-hard-complete",
        "4c881f46251c98f6af182ec8eedbacc2c144db0761fcbbd789a60d7e69c30f69",
    ],
}


def manifest(name, sha):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", name) or not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError("Unexpected package identifier")
    url = f"{API}/{name}/versions/sha256:{sha}/manifest"
    data = json.loads(
        subprocess.check_output(
            [
                "curl",
                "-q",
                "-fsS",
                "--retry",
                "3",
                "--max-time",
                "30",
                "--max-filesize",
                "3000000",
                "-H",
                HEADER,
                url,
            ]
        )
    )
    if data["content_hash"] != sha or data["visibility"] != "public":
        raise ValueError(name)
    return data


def compare(row):
    task, spec, include_ancillary = row
    name = spec["organization_name"] + "/" + spec["task_name"]
    data = manifest(name, spec["content_hash"])
    hashes = {f["path"]: f["content_hash"] for f in data["files"]}
    files = [task / "instruction.md", task / "tests/test.sh"]
    for directory in ["tests"] + (["environment", "solution"] if include_ancillary else []):
        files.extend(
            p
            for p in (task / directory).rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"
        )
    status = {}
    for path in sorted(set(files)):
        rel = path.relative_to(task).as_posix()
        status[rel] = hashlib.sha256(path.read_bytes()).hexdigest() == hashes.get(rel)
    return {
        "id": task.name,
        "hub": name,
        "sha256": spec["content_hash"],
        "compared_local_files": status,
        "uncompared_hub_tests": sorted(
            p for p in hashes if p.startswith("tests/") and p not in status
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    parser.add_argument("task_list", nargs="?", type=Path)
    parser.add_argument(
        "--ancillary", action="store_true", help="Also compare local environment and solution files"
    )
    args = parser.parse_args()
    if args.task_list:
        keys = [line.strip() for line in args.task_list.read_text().splitlines() if line.strip()]
    else:
        keys = [
            p.parent.parent.relative_to(args.sample).as_posix()
            for p in args.sample.glob("*/*/tests/test.sh")
        ]
    if not keys or len(set(keys)) != len(keys):
        parser.error("Empty selection or duplicate keys")
    by_family = {}
    for key in sorted(keys):
        family, name = key.split("/")
        if family not in DATASETS or name in {"", ".", ".."}:
            parser.error(f"Unsupported family/task {key}")
        by_family.setdefault(family, []).append(name)
    result = {}
    for family, names in by_family.items():
        repo, sha = DATASETS[family]
        dataset = manifest(repo, sha)
        specs = {t["task_name"]: t for t in dataset["tasks"]}
        queue = []
        for name in names:
            key = name
            queue.append((args.sample / family / name, specs[key], args.ancillary))
        with ThreadPoolExecutor(3) as pool:
            tasks = list(pool.map(compare, queue))
        matched = [v for t in tasks for v in t["compared_local_files"].values()]
        print(
            f"{family}   {len(tasks)} tasks   {sum(matched)}/{len(matched)} files match",
            file=sys.stderr,
        )
        result[family] = {
            "dataset": repo,
            "version": dataset["version"],
            "sha256": sha,
            "tasks": tasks,
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
