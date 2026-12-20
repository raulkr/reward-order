"""Fetch a pinned Exercism Python comparison suite. Requires only Python 3.10+ and Git."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

PIN = "bc30916671a93fdc615e953aa401233ef6a7e220"
URL = "https://github.com/exercism/python.git"
# SHA-256 of the sorted JSON mapping from the 33 upstream paths to file SHA-256s.
INVENTORY = "d6b73caf9ff11c515b2ee74a3b5758313d27cc877723c6ac99e9a3e49eb0e936"


def fetch(sample, destination):
    tests = sorted((sample / "aider_polyglot").glob("polyglot_python_*/tests/*_test.py"))
    if len(tests) != 33 or len({p.parents[1] for p in tests}) != 33:
        raise ValueError("Expected exactly one exercise test file per selected Python task")
    destination.mkdir(parents=True, exist_ok=True)
    if any(destination.iterdir()):
        raise ValueError("Use an empty destination directory")

    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    changes = {}
    inventory = {}
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", temp, "-c", "credential.helper=", *args], env=env, timeout=120
            )

        git("init", "--bare", "--quiet")
        git("fetch", "--no-tags", "--quiet", "--depth=1", URL, PIN)
        if git("rev-parse", "FETCH_HEAD").decode().strip() != PIN:
            raise RuntimeError("Unexpected upstream commit")
        for test in tests:
            name = test.parents[1].name
            slug = name.removeprefix("polyglot_python_")
            path = f"exercises/practice/{slug}/{test.name}"
            data = git("cat-file", "blob", f"{PIN}:{path}")
            inventory[path] = hashlib.sha256(data).hexdigest()
            if data != test.read_bytes():
                changes[destination / name / test.name] = data

    if hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest() != INVENTORY:
        raise RuntimeError("Upstream tests differ from the verified inventory")
    for path, data in changes.items():
        path.parent.mkdir()
        path.write_bytes(data)
    print(f"Verified {len(inventory)} upstream tests. Saved {len(changes)} changed files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    fetch(args.sample, args.destination)
