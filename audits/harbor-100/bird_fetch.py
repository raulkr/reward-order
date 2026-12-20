"""Fetch the pinned BIRD SQL verifier sample. Python 3.10+ and curl. No tokens."""

import argparse
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Frozen names from the two chosen strata of bird-bench@parity in
# https://github.com/harbor-framework/harbor/blob/3e5af0ba5fa57b180c8b1b088aac24e4f3501958/registry.json
REGISTRY_SHA256 = "da1446bce05eabbd72a25eb9eef5a2f5db94645ce88c28e2497581433b3d2e60"
STRATA = {
    "student_club": (
        1329,
        1330,
        1336,
        1342,
        1350,
        1357,
        1367,
        1368,
        1385,
        1405,
        1418,
        1419,
        1423,
        1428,
        1438,
        1445,
        1449,
        1456,
        1457,
    ),
    "superhero": (738, 746, 752, 764, 765, 786, 799, 802, 813, 814, 816),
}
PIN = "82d1fb0c144d28b1fd9852006cee0a39e74bd4a8"
REPO = "harborframework/harbor-datasets"
API = f"https://huggingface.co/api/datasets/{REPO}/tree/{PIN}"
FILES = (
    "instruction.md",
    "task.toml",
    "tests/evaluate.py",
    "tests/gold.sql",
    "tests/test.sh",
    "environment/db.sqlite",
)
BASE = "datasets/bird-bench"
OUT = Path("bird-bench")


def rank(name):
    return hashlib.sha256(("reward-order-100-v1/bird-bench/" + name).encode()).hexdigest()


def roster():
    return [
        task
        for db, ids in STRATA.items()
        for task in sorted((f"{db}__{i}" for i in ids), key=rank)[:10]
    ]


def get(url):
    return subprocess.check_output(
        [
            "curl",
            "-q",
            "--proto",
            "=https",
            "-fsSL",
            "--retry",
            "3",
            "--retry-all-errors",
            "--connect-timeout",
            "10",
            "--max-time",
            "25",
            "--max-filesize",
            "3500000",
            url,
        ]
    )


def metadata(task):
    prefix = f"{BASE}/{task}/"
    tree = json.loads(get(f"{API}/{prefix[:-1]}?recursive=true"))
    entries = {e["path"]: e for e in tree if e["type"] == "file"}
    return [(task, name, entries[prefix + name]) for name in FILES]


def object_id(meta):
    return ("lfs", meta["lfs"]["oid"]) if "lfs" in meta else ("git", meta["oid"])


def validate(payload, meta):
    kind, expected = object_id(meta)
    if kind == "lfs":
        actual = hashlib.sha256(payload).hexdigest()
    else:
        actual = hashlib.sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()
    if actual != expected or len(payload) != meta["size"]:
        raise ValueError(f"Upstream object or size mismatch for {meta['path']}")


def payload_for(group):
    task, name, meta = group[0]
    existing = next((OUT / t / n for t, n, _ in group if (OUT / t / n).is_file()), None)
    if existing is not None:
        data = existing.read_bytes()
    else:
        endpoint = "resolve" if "lfs" in meta else "raw"
        url = f"https://huggingface.co/datasets/{REPO}/{endpoint}/{PIN}/{BASE}/{task}/{name}"
        data = get(url)
    manifest = {}
    for t, n, metadata in group:
        validate(data, metadata)
        target = OUT / t / n
        if target.exists():
            validate(target.read_bytes(), metadata)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)
        manifest[f"{t}/{n}"] = hashlib.sha256(data).hexdigest()
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=5, choices=range(1, 13))
    parser.add_argument("--manifest", type=Path, help="Optional relative file SHA-256 manifest")
    args = parser.parse_args()
    names = roster()
    groups = {}
    checksums = {}
    with ThreadPoolExecutor(args.jobs) as pool:
        for task_files in pool.map(metadata, names):
            for record in task_files:
                groups.setdefault(object_id(record[2]), []).append(record)
        for batch in pool.map(payload_for, list(groups.values())):
            checksums.update(batch)
    if len(checksums) != len(names) * len(FILES):
        raise RuntimeError("Incomplete sample")
    if args.manifest:
        args.manifest.write_text(json.dumps(checksums, sort_keys=True, indent=2) + "\n")
    print(
        f"Verified {len(names)} BIRD tasks, {len(checksums)} files, {len(groups)} distinct objects"
    )


if __name__ == "__main__":
    main()
