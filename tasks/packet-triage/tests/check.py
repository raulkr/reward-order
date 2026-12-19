"""Independent hand-labeled reference, isolated from the agent workspace."""
import json
from pathlib import Path
import sys

def mark(action, *events):
    return {"action": action, "events": list(events)}

def packet(route, comments):
    return {"route": route, "comments": comments}

expected = {
    "AQ-017": packet("ready", {
        "01": mark("accept_reply", "EV-12"),
        "1": mark("accept_reply", "EV-16"),
        "P3": mark("accept_reply", "EV-19"),
    }),
    "AQ-071": packet("return", {
        "01": mark("correct_reference", "EV-21"),
        "R2": mark("complete_reply", "EV-22"),
        "Q6": mark("request_reply"),
    }),
    "AQ-172": packet("escalate", {
        "C1": mark("resolve_conflict", "EV-25", "EV-3"),
        "C2": mark("request_reply", "EV-27"),
        "C3": mark("accept_reply", "EV-28"),
    }),
    "AQ-173": packet("return", {
        "C1": mark("correct_reference", "EV-29"),
        "C2": mark("request_reply"),
        "C3": mark("accept_reply", "EV-31"),
    }),
    "AQ-174": packet("escalate", {
        "C1": mark("resolve_conflict", "EV-32", "EV-33"),
        "C2": mark("accept_reply", "EV-35"),
    }),
    "AQ-180": packet("ready", {
        "p3": mark("accept_reply", "EV-36"),
        "P3": mark("accept_reply", "EV-39"),
    }),
}

def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate key")
    return data

def fail(message):
    print("FAIL", message)
    sys.exit(42)

path = Path("/app/output/report.json")
try:
    if not path.is_file() or path.is_symlink():
        fail("missing regular report.json")
    if path.stat().st_size > 1_000_000:
        fail("report too large")
    actual = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
except (ValueError, RecursionError, OSError) as error:
    fail(f"invalid report ({type(error).__name__})")
if not isinstance(actual, dict) or set(actual) != set(expected):
    fail("packet ID set differs from the register")
errors = []
for key, sample in expected.items():
    row = actual[key]
    if not isinstance(row, dict) or set(row) != set(sample):
        errors.append(f"{key} fields")
        continue
    if row['route'] != sample['route']:
        errors.append(f"{key} route")
    comments = row['comments']
    if not isinstance(comments, dict) or set(comments) != set(sample['comments']):
        errors.append(f"{key} comment IDs")
        continue
    for cid, ref in sample['comments'].items():
        if comments[cid] != ref:
            errors.append(f"{key}/{cid} action or evidence")
if errors:
    fail(", ".join(errors))
print("PASS 6 packet routes and 16 comment decisions including evidence")
