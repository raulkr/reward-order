"""Compare two samples with public Harbor Hub package manifests. No credentials."""

import concurrent.futures as cf
import hashlib
import json
import subprocess
import sys
from pathlib import Path

API = "https://api.harborframework.com/functions/v1/api/v1/packages"
HEADER = "Harbor-API-Version: 2026-12-07.websocket-trial-summary-relay-url-leaderboards"
DATASETS = {
    "arc_agi_2": (
        "arcprize/arc-agi-2",
        "eb5b06cd04808ec3b88a6fe065b81f28b6d5c9deff35b895f1f8931b49eb7809",
    ),
    "dabstep": (
        "adyen/dabstep",
        "0edf62c0bdf7003b1d1f934f1547df1c051877e076d5b6f6a2d99caf8b6432b3",
    ),
}


def manifest(name, sha):
    url = f"{API}/{name}/versions/sha256:{sha}/manifest"
    data = json.loads(
        subprocess.check_output(
            [
                "curl",
                "-q",
                "-fsS",
                "--retry",
                "2",
                "--max-time",
                "25",
                "--max-filesize",
                "900000",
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
    task, spec = row
    name = spec["organization_name"] + "/" + spec["task_name"]
    data = manifest(name, spec["content_hash"])
    files = {r["path"]: r["content_hash"] for r in data["files"]}
    local = [task / "instruction.md", *sorted((task / "tests").rglob("*"))]
    status = {
        p.relative_to(task).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        == files.get(p.relative_to(task).as_posix())
        for p in local
        if p.is_file()
    }
    return {
        "id": task.name,
        "hub": name,
        "sha256": spec["content_hash"],
        "compared_local_files": status,
    }


def main(root):
    result = {}
    for family, (repo, sha) in DATASETS.items():
        specs = {t["task_name"]: t for t in manifest(repo, sha)["tasks"]}
        queue = [
            (p, specs[p.name.removeprefix("dabstep-")])
            for p in sorted((root / family).iterdir())
            if p.is_dir()
        ]
        if len(queue) != 20:
            raise ValueError(family)
        with cf.ThreadPoolExecutor(3) as pool:
            result[family] = {
                "dataset": repo,
                "sha256": sha,
                "tasks": list(pool.map(compare, queue)),
            }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
