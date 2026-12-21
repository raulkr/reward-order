"""Fetch pinned Reasoning Gym tasks from public Harbor Hub, without executing them.

Run with Python 3.10+ and curl. The destination must be new.
"""
import argparse
import concurrent.futures
import hashlib
import io
import json
import re
import subprocess
import tarfile
import urllib.parse
from pathlib import Path

API = "https://api.harborframework.com/functions/v1/api/v1/packages"
HEADER = "Harbor-API-Version: 2026-12-07.websocket-trial-summary-relay-url-leaderboards"
DATASET = "reasoning-gym/reasoning-gym-easy"
PIN = "1e82e6a129de757f0cdca355db373131c5b5dc9d9bf03d1ceabea67fde5e57a9"
FILES = {
    "instruction.md", "environment/Dockerfile", "solution/answer.txt", "solution/solve.sh",
    "tests/test.sh", "tests/test_output.py", "tests/dataset_name.txt",
    "tests/dataset_params.json", "tests/entry_data.json",
}


def get(url, *, api=False):
    args = ["curl", "-q", "-fsS", "--proto", "=https", "--max-filesize", "2000000",
            "--retry", "2", "--max-time", "40"]
    if api:
        args.extend(["-H", HEADER])
    result = subprocess.run([*args, url], capture_output=True)
    if result.returncode:
        raise RuntimeError(f"Download failed with curl exit code {result.returncode}")
    return result.stdout


def manifest(name, digest):
    data = json.loads(get(f"{API}/{name}/versions/sha256:{digest}/manifest", api=True))
    if data["content_hash"] != digest or data["visibility"] != "public":
        raise ValueError(f"Unexpected Harbor manifest for {name}")
    return data


def fetch(name, spec, inventory, root):
    if not re.fullmatch("reasoning-gym-[a-z0-9-]+", name):
        raise ValueError(f"Unexpected task name {name!r}")
    if spec["sha256"] != inventory[name]["content_hash"] or set(spec["files"]) != FILES:
        raise ValueError(f"Task pin or file list mismatch for {name}")
    info = manifest("reasoning-gym/" + name, spec["sha256"])
    if info["id"] != inventory[name]["task_version_id"]:
        raise ValueError(f"Wrong task version for {name}")
    expected = {row["path"]: row["content_hash"] for row in info["files"]}
    if set(expected) != FILES | {"task.toml"} or not spec["files"].items() <= expected.items():
        raise ValueError(f"Task content differs from the sample manifest for {name}")
    transfer = json.loads(get(f"{API}/versions/{info['id']}/archive", api=True))
    url = transfer["url"]
    host = urllib.parse.urlsplit(url).hostname or ""
    if not host.endswith((".supabase.co", ".harborframework.com")) or transfer["method"] != "GET":
        raise ValueError("Unexpected Harbor storage endpoint")
    content = get(url)
    target = root / name
    with tarfile.open(fileobj=io.BytesIO(content), mode="r:gz") as tar:
        if sorted(tar.getnames()) != sorted(expected):
            raise ValueError(f"Unexpected archive entries for {name}")
        for path, digest in expected.items():
            item = tar.getmember(path)
            if not item.isfile() or item.size > 2_000_000:
                raise ValueError(f"Unexpected file type or size for {name}/{path}")
            data = tar.extractfile(item).read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Corrupt file {name}/{path}")
            out = target / path
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
            if path.endswith(".sh"):
                out.chmod(0o755)
    return len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path, help="Reasoning Gym sample.json")
    parser.add_argument("destination", type=Path, help="New directory for unpacked tasks")
    options = parser.parse_args()
    sample = json.loads(options.sample.read_text())
    options.destination.mkdir(parents=True, exist_ok=False)
    dataset = manifest(DATASET, PIN)
    inventory = {row["task_name"]: row for row in dataset["tasks"]}
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(fetch, name, spec, inventory, options.destination)
                for name, spec in sample.items()]
        count = sum(job.result() for job in jobs)
    print(f"Verified {count} files across {len(sample)} tasks from {DATASET}@sha256:{PIN}")


if __name__ == "__main__":
    main()
