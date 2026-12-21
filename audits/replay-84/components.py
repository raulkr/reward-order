"""Compare private traceback sites, including failures hidden in test_solution.

Run after batch.py. The JSON emitted on stdout contains no assertions, values or
parameters. Line numbers refer to the Hub verifier before the scoring change.
A new:N site denotes a line added by the patch at its candidate line number N.
"""
import argparse
import json
from pathlib import Path
import re
import tarfile

from archives import read
from grade import brief, NODE, sha
from prepare import DATA

ROOT = Path(__file__).resolve().parent
FRAME = re.compile(r"^\S*test_outputs\.py:(\d+):[ \t]*(.*)$", re.M)
COMPONENT = re.compile(r"^FAIL: (component_\d+_[a-z0-9_]+): (.*)$", re.M)


def translate(task, pin):
    """Map changed verifier coordinates using the single byte-exact diff hunk."""
    patch = (DATA / "patches" / f"{task}.patch").read_bytes()
    if sha(patch) != pin["patch_sha256"]:
        raise ValueError("Unexpected patch bytes")
    first = old = new = pin["hub_hunk_line"]
    lookup = {}
    for row in patch.splitlines()[3:]:
        if row[:1] != b"-":
            lookup[new] = old if row[:1] == b" " else f"new:{new}"
            new += 1
        if row[:1] != b"+":
            old += 1

    def source(n):
        if n < first:
            return n
        return lookup[n] if n < new else n + old - new

    return source


def category(message):
    # Known exceptions in the three aggregate tests. Do not expose their values.
    if message.startswith("Expected one row per non-null "):
        return "distinct_key"
    if message.startswith("Row count mismatch:"):
        return "row_count"
    if "lost_revenue calculation incorrect" in message:
        return "lost_revenue"
    return "unclassified"


def details(text, summary, source=int):
    """Retain sites and compare error text privately, independently of scores."""
    if summary.get("state") not in ("scored", "test_error"):
        return None, None
    nodes = NODE.findall(text)
    if len(nodes) != summary["collected"] or not nodes:
        return None, None

    # Pytest prints setup errors ahead of assertion failures in this suite.
    failures = [(node, state) for wanted in ("ERROR", "FAILED")
                for node, state in nodes if state == wanted]
    comp = COMPONENT.findall(text)
    labels = {name: category(msg) for name, msg in comp}
    traces = []
    lines = []
    for number, rest in FRAME.findall(text):
        lines.append(source(int(number)))
        if re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*(?:Error|Exception)", rest):
            traces.append((lines, rest))
            lines = []
    if len(traces) != len(failures) or lines:
        return None, None
    if comp and not any(node == "test_solution" for node, _ in failures):
        return None, None
    records = []
    for (node, state), (frames, error) in zip(failures, traces):
        if node == "test_solution" and not labels:
            return None, None
        records.append({
            "test": brief(node), "status": state, "lines": frames,
            "exception": error, "components": labels if node == "test_solution" else {},
        })
    # The private side of the comparison. Keep parameter values and messages
    # in memory only. A different sample row can change these at the same site.
    messages = re.findall(r"^E[ \t]+(.*)$", text, re.M)
    return records, (failures, messages, comp)


def compare(left, right, messages=False):
    a, b = left[0], right[0]
    if a is None or b is None:
        return None
    if messages:
        return left[1] == right[1]
    if any("unclassified" in row["components"].values() for row in a + b):
        return None
    return a == b


def check(archive, run, pin):
    summary = json.loads((run / "summary.json").read_text())
    source = translate(summary["task"], pin)
    with tarfile.open(archive, "r:gz") as stream:
        saved = read(stream, "verifier/test-stdout.txt").decode(errors="replace")
    a = details(saved, summary["archived"])
    b = details((run / "original.log").read_text(errors="replace"), summary["original"])
    c = details((run / "patched.log").read_text(errors="replace"), summary["patched"], source)
    return {
        "archived": a[0], "original": b[0], "patched": c[0],
        "historical_sites_match": compare(a, b),
        "patched_sites_match": compare(b, c),
        "historical_messages_match": compare(a, b, messages=True),
        "patched_messages_match": compare(b, c, messages=True),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--runs", default="runs", help="Run subdirectory of workspace")
    parser.add_argument("--partial", action="store_true", help="Skip unfinished pairs")
    args = parser.parse_args()
    rows = json.loads((ROOT / "roster.json").read_text())
    pins = json.loads((ROOT / "provenance.json").read_text())["tasks"]
    output = {}
    for row in rows:
        uid = row["trial"]
        run = args.workspace / args.runs / uid
        if args.partial and not (run / "summary.json").is_file():
            continue
        output[uid] = check(args.workspace / "raw" / uid / "archive", run, pins[row["task"]])
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
