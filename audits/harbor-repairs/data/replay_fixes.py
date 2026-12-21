"""For each accepted change with an inferred grouping rule, test the proposed check.

Run in the audit working directory. The original checkouts are not modified.
No branches, commits, or pull requests are created by this program.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from batch import accepted_keys, accepted_copy, paired


def process(args):
    candidates = {}
    for f in sorted(args.observations.glob("*.json")):
        obs = json.loads(f.read_text())
        name = obs["id"]
        if name not in args.allowed:
            continue
        if accepted_copy(obs):
            op = "double"
        elif keys := accepted_keys(obs):
            op = keys[0]
        else:
            continue
        state = {"mutation": op}
        candidates[name] = state
        try:
            state["edits"] = paired(
                obs, args.hub, args.source, args.proposals, op == "double"
            )
        except ValueError as exc:
            state["review"] = str(exc)
            continue
        if args.generate_only:
            continue
        for version, folder, flags in [
            ("before", args.before, []),
            ("after", args.after, ["--patches", str(args.proposals / "git")]),
        ]:
            result = folder / f.name
            # Reuse completed entries only if the verifier hash matches.
            if not result.exists():
                command = [
                    sys.executable,
                    str(Path(__file__).with_name("run.py")),
                    str(args.pool),
                    str(args.source),
                    str(folder),
                    "--tasks",
                    name,
                    "--model",
                    obs["model"],
                    "--edit",
                    op,
                    *flags,
                ]
                subprocess.run(command, check=True, stdout=sys.stderr)
            r = json.loads(result.read_text())
            edit = r.get(op, {})
            assert r["tests"] == state["edits"]["git"][version]
            state[version] = bool(
                r["exit"] == 0
                and r["solve"] == 0
                and r.get("reference", {}).get("reward") == 1
                and edit.get("applied")
                and r.get("model") == obs["model"]
                and r.get("key") == obs["key"]
                and edit.get("reward") == (1 if version == "before" else 0)
            )
            if not state[version]:
                break
    return candidates


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["pool", "observations", "hub", "source", "proposals", "before", "after"]:
        p.add_argument(k, type=Path)
    p.add_argument("--generate-only", action="store_true")
    args = p.parse_args()
    args.allowed = {t["id"] for t in json.loads(args.pool.read_text())}
    print(json.dumps(process(args), indent=2))
