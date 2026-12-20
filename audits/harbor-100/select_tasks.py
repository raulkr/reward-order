"""Deterministic selection on the pinned public Harbor adapter snapshot."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

SEED = "reward-order-100-v1/"
REV = "37db108843a49bb31a592e37a75e2c40dc3f9749"
GROUPS = ["arc_agi_2", "dabstep", "officeqa", "spreadsheetbench-verified"]


def names(root):
    def ls(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).splitlines()

    assert ls("rev-parse", "HEAD") == [REV]
    out = {}
    for g in GROUPS:
        paths = ls("ls-tree", "-d", "--name-only", f"HEAD:datasets/{g}")
        print(g, len(paths), file=sys.stderr)
        out[g] = sorted(
            paths, key=lambda n: hashlib.sha256((SEED + g + "/" + n).encode()).digest()
        )[:20]
        assert len(set(out[g])) == 20
    return out


def checkout(root):
    out = names(root)
    patterns = [
        f"/datasets/{g}/{n}/{suffix}"
        for g, ns in out.items()
        for n in ns
        for suffix in ("tests/", "instruction.md", "task.toml")
    ]
    subprocess.run(
        ["git", "-C", str(root), "sparse-checkout", "set", "--no-cone", "--stdin"],
        input="\n".join(patterns) + "\n",
        text=True,
        check=True,
    )
    subprocess.run(["git", "-C", str(root), "checkout", "--quiet", "--detach", REV], check=True)
    return out


if __name__ == "__main__":
    print(json.dumps(checkout(Path(sys.argv[1])), indent=2))
