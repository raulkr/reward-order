"""Fetch the pinned 100-task sample for local testing. Requires Python 3.10+, Git and curl."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from select_tasks import GROUPS, REV

HERE = Path(__file__).resolve().parent
UPSTREAM = "https://github.com/harbor-framework/harbor-datasets.git"
SAMPLE_SHA256 = "4e36e61903e720ce60c968e6fa82593a577d04c59a4cd01ddc84ee61f942ebff"


def hashes(folder):
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.rglob("*")
        if p.is_file()
    }


def fetch_github(repo, staged):
    # Only fetch public objects, even if the caller uses custom Git credential helpers.
    env = dict(
        os.environ,
        GIT_TERMINAL_PROMPT="0",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_COUNT="0",
        GIT_ASKPASS="",
    )
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG_PARAMETERS"):
        env.pop(key, None)

    def git(*args):
        subprocess.run(["git", "-C", str(repo), *args], env=env, check=True)

    repo.mkdir()
    git("init", "--quiet")
    git("remote", "add", "origin", UPSTREAM)
    git("config", "remote.origin.promisor", "true")
    git("config", "remote.origin.partialclonefilter", "blob:none")
    git("fetch", "--quiet", "--no-tags", "--depth=1", "--filter=blob:none", "origin", REV)
    git("update-ref", "HEAD", REV)
    subprocess.run(
        [sys.executable, "-B", HERE / "materialize.py", repo, staged],
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    for group in GROUPS:
        if len(list((staged / group).glob("*/tests/test.sh"))) != 20:
            raise RuntimeError(f"Incomplete sample for {group}")


def fetch_bird(staged):
    subprocess.run([sys.executable, "-B", HERE / "bird_fetch.py"], cwd=staged, check=True)
    folder = staged / "bird-bench"
    expected = json.loads((HERE / "bird_manifest.json").read_text())
    if hashes(folder) != expected:
        raise RuntimeError("BIRD sample differs from the audit manifest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="Empty directory or new directory path")
    dest = parser.parse_args().destination.expanduser().absolute()
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        parser.error(f"Cannot prepare destination ({exc})")
    if any(dest.iterdir()):
        parser.error("Destination must be empty")
    # Avoid partial outputs on network errors. The temporary clone is never published.
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / "sample"
        staged.mkdir()
        fetch_github(Path(tmp) / "source", staged)
        fetch_bird(staged)
        inventory = json.dumps(hashes(staged), sort_keys=True).encode()
        if hashlib.sha256(inventory).hexdigest() != SAMPLE_SHA256:
            raise RuntimeError("Downloaded files differ from the original audit inputs")
        for directory in staged.iterdir():
            directory.rename(dest / directory.name)
    print(
        f"Fetched 100 tasks into {dest}. Keep this directory private. It contains reference answers."
    )


if __name__ == "__main__":
    main()
