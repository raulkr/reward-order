"""Run an independent consistency check over the published scores with just Python."""

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def verify(data):
    rows = data["tasks"]
    summary = data["summary"]
    assert len(rows) == len({r["shape"] for r in rows}) == len({r["id"] for r in rows}) == 100
    total = failures = signals = shifts = 0
    for row in rows:
        t = row["first"]
        assert t["reference"]["reward"] == t["roundtrip"]["reward"] == 1
        flags = {k for k, v in t.items() if v.get("events") and v["reward"] == 1}
        assert flags == set(row["active_survivors"])
        assert all(t[k] == row["repeat"][k] for k in flags)
        signals += bool(flags)
        shifts += len(flags)
        for scores in (t, row["repeat"], *row["followups"].values()):
            for s in scores.values():
                total += 1
                if s["reward"] is None:
                    assert s["reason"] == "timeout"
                    failures += 1
                else:
                    assert s["reward"] in [0, 1] and s["tests"]
        cat = row["category"]
        extra = row["followups"]
        assert (row["status"] == "gap") == bool(cat)
        if cat == "newer":
            op = row["operator_search"]
            assert op["newer_baseline"]["status"] == op["baseline"]["status"] == "pass"
            assert row["certificates"]
            for ident, cert in row["certificates"].items():
                assert op["variants"][ident]["original"] == "pass" and cert["reward"] == 1
                assert (
                    op["variants"][ident]["newer"] == cert["newer"]
                    and cert["newer"]["status"] == "fail"
                )
                total += 1
        if cat == "numeric":
            assert (
                extra["gaps"] == extra["gaps2"] and extra["gaps"]["missing_numbers"]["reward"] == 1
            )
        if cat == "range":
            assert "offset" in flags and extra["bounds1"] == extra["bounds2"]
            assert extra["bounds1"]["large_offset"]["reward"] == 1
        if cat == "path":
            assert "discard" in flags
        if cat == "chart":
            e = extra["empty"]["confirm_empty"]
            assert "erase_plot" in flags and e["reward"] == 1 and e["events"]["became_empty"] > 0
            assert e["events"].get("still_populated", 0) == 0
    assert dict(Counter(r["status"] for r in rows)) == summary["statuses"]
    assert (signals, shifts, total, failures) == tuple(
        summary[k]
        for k in ("flagged_graders", "accepted_changes", "script_attempts", "script_timeouts")
    )
    print(
        f"{len(rows)} unique suites, {signals} flagged, {shifts} accepted changes, {total - failures} script rewards, {failures} timeout."
    )
    print("Reviewed outcomes:", summary["statuses"])


if __name__ == "__main__":
    path = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else HERE.parents[1] / "docs/graders-100/results.json"
    )
    verify(json.loads(path.read_text()))
