"""Read only the selected grader and instruction objects from a partial clone."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from select_tasks import names


def materialize(root, target):
    selection = names(root)
    entries = {}
    for g, tasks in selection.items():
        tree = subprocess.check_output(
            ["git", "-C", str(root), "ls-tree", "-r", "HEAD:datasets/" + g], text=True
        )
        for row in tree.splitlines():
            desc, path = row.split("\t", 1)
            name, _, tail = path.partition("/")
            if name in tasks and (
                tail in ("instruction.md", "task.toml") or tail.startswith("tests/")
            ):
                mode, kind, oid = desc.split()
                if kind != "blob" or not mode.startswith("100") or ".." in Path(path).parts:
                    raise ValueError(path)
                entries[g + "/" + path] = oid
    print(f"Selected {len(entries)} files", file=sys.stderr)
    missing = []
    for name, oid in entries.items():
        if not (target / name).exists():
            missing.append(oid)
    if missing:
        subprocess.run(
            [
                "git",
                "-C",
                str(root),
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
            input="".join(s + "\n" for s in sorted(set(missing))),
            text=True,
            check=True,
        )
    with subprocess.Popen(
        ["git", "-C", str(root), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as proc:
        for name, oid in entries.items():
            proc.stdin.write((oid + "\n").encode())
            proc.stdin.flush()
            hashed, typ, size = proc.stdout.readline().split()
            assert hashed.decode() == oid and typ == b"blob"
            payload = proc.stdout.read(int(size))
            assert hashlib.sha1(b"blob " + size + b"\0" + payload).hexdigest() == oid
            assert proc.stdout.read(1) == b"\n"
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
        proc.stdin.close()
    return selection


if __name__ == "__main__":
    print(json.dumps(materialize(*map(Path, sys.argv[1:])), indent=2))
