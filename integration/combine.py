"""Combine score-only records and repair outcomes from the frozen runners."""

from pinned import locked, read
from python_run import classify


def dbt(root, row):
    key = row["id"]
    obs = read(root / "observed" / (key + ".json"))
    if obs["id"] != key or (
        obs.get("tests") and obs["tests"] != row["files"]["tests/test_outputs.py"]
    ):
        raise ValueError("Verifier mismatch")
    ref = obs.get("reference", {}).get("reward")
    op = next((x for x in ("collapse", "double", "omit", "pair") if x in obs), None)
    edit = obs.get(op, {})
    score = edit.get("reward")
    if obs["exit"] or obs.get("solve") != 0 or ref is None:
        state = "error"
    elif ref != 1:
        state = "control"
    elif (
        not edit.get("applied")
        or score is None
        or edit.get("errors")
        or edit.get("build")
    ):
        state = "partial"
    elif score == 1:
        state = "flag"
    else:
        state = "no_flag"
    flags = [op] if state == "flag" else []
    changes = read(root / "changes.json").get(key, {})
    repair = "none"
    runs = {}
    if flags:
        repair = "abstain"
        if "edits" in changes:
            repair = "candidate"
            for name in ("before", "after"):
                file = root / name / (key + ".json")
                if file.is_file():
                    runs[name] = read(file)
            if changes.get("before") and changes.get("after"):
                b, a = runs["before"], runs["after"]
                if (
                    b["reference"]["reward"]
                    == a["reference"]["reward"]
                    == b[op]["reward"]
                    == 1
                    and a[op]["reward"] == 0
                    and a[op]["failed"]
                    and not a[op]["errors"]
                    and b[op]["after"] == a[op]["after"]
                    and b["before"] == a["before"]
                ):
                    repair = "validated"
    return dict(
        id=key,
        state=state,
        reference=ref,
        flags=flags,
        attempts=sum("reward" in obs.get(x, {}) for x in ("reference", op)),
        observed=obs,
        repair=repair,
        proposal=changes,
        replays=runs,
    )


def reasoning(root, row):
    key = row["id"]
    orig = read(root / "release.json")[key]
    current = read(root / "main.json")[key]
    flags = orig["flags"]
    state = "flag" if flags else "no_flag"
    if orig["scores"]["reference"] != 1 or orig["scores"]["padding"] != 1:
        state = "control"
    repair = "abstain" if flags else "none"
    after = None
    if key in read(root / "changes.json"):
        after = read(root / "patched.json")[key]
        repair = "candidate"
        if current["scores"]["reference"] == after["scores"]["reference"] == 1 and any(
            current["scores"].get(k) == 1
            and after["scores"].get(k) is not None
            and after["scores"][k] < 1
            for k in ("extra_word", "extra_csv")
        ):
            repair = "validated"
    return dict(
        id=key,
        state=state,
        reference=orig["scores"]["reference"],
        flags=flags,
        repeat_flags=[k for k in flags if k in current["flags"]],
        attempts=len(orig["scores"]) + len(current["scores"]),
        release=orig,
        upstream=current,
        patched=after,
        repair=repair,
    )


def observations(out):
    reports = []
    for row in locked()["tasks"]:
        family = row["family"]
        if family == "dbt":
            r = dbt(out / "dbt", row)
        elif family == "gym":
            r = reasoning(out / "gym", row)
        else:
            r = read(out / "python" / (row["id"] + ".json"))
            if r["id"] != row["id"] or classify(r) != r["state"]:
                raise ValueError("Observation mismatch")
            r["repair"] = "unsupported"
        reports.append(dict(family=family, **r))
    return reports
