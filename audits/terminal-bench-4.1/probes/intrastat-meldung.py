"""Replay the archive metadata rule on synthetic XML receipts, without services."""
import base64
import json
import re
import sys
from pathlib import Path

root = Path("/src/tasks/intrastat-meldung")
sys.path.insert(0, str(root / "tests"))
import rules

policy = (root / "environment/shared/sop/04-archive-policy.md").read_text()
period = re.search(r"`period`: `([0-9-]+)`", policy)[1]
filer = re.search(r"`filer-number`: `(\w+)`", policy)[1]
path = f"/intrastat/{period[:4]}/{period}/outgoing_goods-filed.xml"
payload = b"<SyntheticExample/>"
portal_time = "2026-06-01T09:30:00+00:00"

def accepts(stamp):
    meta = {"filer-number": filer, "period": period, "filed-at": stamp,
            "confirmation-number": "SAMPLE"}
    record = {"metadata": meta, "content_b64": base64.b64encode(payload).decode()}
    results = rules.evaluate_archive_artifact(
        path, "SAMPLE", {path: record}, expected_bytes=payload
    )
    return all(passed for _, passed in results)

print(json.dumps({
    "correct_timestamp": accepts(portal_time),
    "empty": accepts(""),
    "non_iso": accepts("yesterday"),
    "other_instant": accepts("2026-06-01T10:30:00+00:00"),
}))
