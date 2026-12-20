"""Controlled final outputs. Never persist any reference answers on the host."""

import json
import re
import sqlite3
from decimal import Decimal
from pathlib import Path

TESTS = Path("/tests")


def cases(path, ref, equiv, wrong, boundary, kind, **detail):
    assert ref != equiv and ref != wrong
    return (
        Path(path),
        {
            "reference": ref,
            "equivalent": equiv,
            "wrong": wrong,
            "missing": None,
            "boundary": boundary,
        },
        {"boundary_kind": kind, "detail": detail},
    )


def grid():
    data = json.loads((TESTS / "expected.json").read_text())
    ref = json.dumps(data, separators=(",", ":"))
    equiv = json.dumps(data, indent=2)
    wrong = json.loads(ref)
    wrong[0][0] = (wrong[0][0] + 1) % 10
    for row in data:
        for i, v in enumerate(row):
            if type(v) is int and v in (0, 1):
                row[i] = bool(v)
                return cases(
                    "/testbed/output.json",
                    ref,
                    equiv,
                    json.dumps(wrong),
                    json.dumps(data),
                    "boolean_cell",
                    edits=1,
                )
    data[0][0] = str(data[0][0])
    return cases(
        "/testbed/output.json",
        ref,
        equiv,
        json.dumps(wrong),
        json.dumps(data),
        "quoted_cell",
        edits=1,
    )


def sql(task):
    db = sqlite3.connect("file:/app/db.sqlite?mode=ro", uri=True)
    raw = (TESTS / "gold.sql").read_text().strip()
    q = raw.rstrip(";")
    rows = db.execute(raw).fetchall()
    equiv = "\n  " + raw + "\n"
    assert db.execute(equiv).fetchall() == rows
    wrong = "SELECT NULL WHERE 0" if rows else "SELECT 1"
    assert set(db.execute(wrong)) != set(rows)
    detail = {}
    if task in ("student_club__1405", "student_club__1456"):
        # Restore the sort key for an independent check of strict ordering.
        if task.endswith("1405"):
            keyed = rows
            boundary = f"SELECT * FROM (\n{q}\n) ORDER BY 2 DESC"
            asc = True
        else:
            agg = re.search(r"ORDER BY\s+(SUM\([^)]+\))", q, re.IGNORECASE)[1]
            expanded = re.sub(
                r"\s+FROM\s+", ", " + agg + " AS audit_spend FROM ", q, count=1, flags=re.IGNORECASE
            )
            keyed = db.execute(expanded).fetchall()
            assert [r[:-1] for r in keyed] == rows
            boundary = (
                f"WITH q AS (\n{expanded}\n) "
                "SELECT first_name, last_name FROM q ORDER BY audit_spend ASC"
            )
            asc = False
        keys = [r[-1] for r in keyed]
        assert keys == sorted(keys, reverse=not asc)
        changed = db.execute(boundary).fetchall()
        assert sorted(changed) == sorted(rows)
        detail["strict_inversion"] = len(set(keys)) > 1 and changed != rows
        detail["no_edit"] = not detail["strict_inversion"]
        kind = "reverse_order"
    else:
        boundary = f"WITH q AS (\n{q}\n) SELECT * FROM q UNION ALL SELECT * FROM q"
        changed = db.execute(boundary).fetchall()
        assert len(changed) == 2 * len(rows)
        kind = "duplicate_rows"
        detail["no_edit"] = not rows
    assert set(changed) == set(rows)
    return cases(
        "/app/answer.sql", raw, equiv, wrong, boundary, kind, membership_unchanged=True, **detail
    )


def text(family):
    if family == "dabstep":
        script = (TESTS / "test.sh").read_text()
        ref = script.split("<<'ANSWER_EOF'\n")[1].split("\nANSWER_EOF")[0].strip()
    else:
        ref = str(json.loads((TESTS / "config.json").read_text())["expected_answer"]).strip()
    scalar = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)(%?)", ref)
    if scalar:
        number = Decimal(scalar[1])
        wrong = str(abs(number) * 10 + 100) + scalar[2]
        if number:
            boundary = ref[1:] if ref.startswith("-") else "-" + ref.lstrip("+")
            kind = "flip_sign"
        else:
            boundary = "0.00" + scalar[2]
            kind = "zero_format"
    else:
        wrong = "UNRELATED ANSWER"
        if ref.startswith("["):
            boundary = ref.rsplit(", ", 1)[0] + "]"
            kind = "omit_last"
        elif "," in ref:
            boundary = ref.rsplit(",", 1)[0]
            kind = "omit_last"
        else:
            boundary = ref.swapcase()
            kind = "case_change"
    assert boundary != ref
    return cases("/app/answer.txt", ref, "  " + ref + "  \n", wrong, boundary, kind)


def variants(family, task):
    if family == "arc_agi_2":
        return grid()
    if family == "bird-bench":
        return sql(task)
    if family in ("officeqa", "dabstep"):
        return text(family)
    raise ValueError(family)
