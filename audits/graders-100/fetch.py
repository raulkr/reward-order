"""Download the pinned public task subsets. Do not publish the resulting directory."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from choose import BASE, A, B, fingerprint

PIN = "37db108843a49bb31a592e37a75e2c40dc3f9749"
URL = "https://github.com/harbor-framework/harbor-datasets.git"


def fetch(repo, out):
    def run(*cmd):
        return subprocess.check_output(["git", "-C", repo, *cmd])

    if run("rev-parse", "HEAD").decode().strip() != PIN:
        raise RuntimeError("Wrong dataset commit")
    roster = json.loads((BASE / "sample.json").read_text())
    entries = {}
    for family in (A, B):
        for row in run("ls-tree", "-r", "HEAD:datasets/" + family).decode().splitlines():
            desc, path = row.split("\t", 1)
            slug, _, tail = path.partition("/")
            key = family + "/" + slug
            if key not in roster:
                continue
            if (
                tail.startswith("tests/")
                or tail == "instruction.md"
                or (family == B and tail == "solution/solve.sh")
                or (
                    family == A
                    and tail.startswith("environment/workspace/")
                    and tail.endswith(".py")
                )
            ):
                mode, kind, oid = desc.split()
                assert kind == "blob" and mode.startswith("100") and ".." not in Path(path).parts
                entries[family + "/" + path] = oid
    ids = sorted(set(entries.values()))
    subprocess.run(
        [
            "git",
            "-C",
            repo,
            "-c",
            "fetch.negotiationAlgorithm=noop",
            "fetch",
            "--no-tags",
            "--no-write-fetch-head",
            "--no-recurse-submodules",
            "--filter=blob:none",
            "--stdin",
            "origin",
        ],
        input="".join(i + "\n" for i in ids).encode(),
        check=True,
    )
    with subprocess.Popen(
        ["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for rel, oid in entries.items():
            proc.stdin.write((oid + "\n").encode())
            proc.stdin.flush()
            ob, typ, size = proc.stdout.readline().split()
            assert ob.decode() == oid and typ == b"blob"
            contents = proc.stdout.read(int(size))
            assert len(contents) == int(size) and proc.stdout.read(1) == b"\n"
            dest = out / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(contents)
        proc.stdin.close()
    for key, v in roster.items():
        assert fingerprint(out / key) == (v["shape"], v["test_methods"], v["test_sha256"])
    print("Verified", len(roster), "graders and downloaded", len(entries), "files.")


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Use an empty directory")
    if len(sys.argv) > 2:
        fetch(Path(sys.argv[2]), out)
    else:
        with tempfile.TemporaryDirectory(dir=out.parent) as temp:
            for args in [
                ["init", "-q"],
                ["remote", "add", "origin", URL],
                ["config", "remote.origin.promisor", "true"],
                ["config", "remote.origin.partialclonefilter", "blob:none"],
                ["fetch", "--no-tags", "--depth=1", "--filter=blob:none", "origin", PIN],
                ["update-ref", "HEAD", PIN],
            ]:
                subprocess.run(["git", "-C", temp, *args], check=True)
            fetch(Path(temp), out)
