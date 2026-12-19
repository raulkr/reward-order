"""Rerun the stock workbook grader after a reversible, cosmetic sheet rename."""
import csv
import json
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import openpyxl

task = Path("/src/tasks/fin-saccr-rwa")
app = Path("/app")
logs = Path("/logs/verifier")
book = app / "output/sa_ccr_workings.xlsx"
table = app / "output/sa_ccr_results.csv"


def grade():
    # Each clean process gets a fresh workbook reader and a fresh CSV reader.
    run = subprocess.run(["bash", "/tests/test.sh"], cwd=app,
                         stdout=subprocess.PIPE, text=True, timeout=120)
    rows = json.loads((logs / "ctrf.json").read_text())["results"]["tests"]
    reward = int((logs / "reward.txt").read_text())
    assert rows and run.returncode == 1 - reward
    return {"reward": reward, "criteria": len(rows),
            "failed": [r["name"] for r in rows if r["status"] != "passed"]}


def cells(wb):
    return [[(c.coordinate, c.data_type, c.value) for row in sheet
             for c in row if c.value is not None] for sheet in wb]


shutil.copytree(task / "environment/data", app / "inputs", dirs_exist_ok=True)
subprocess.run([sys.executable, task / "solution/solve.py"], cwd=app,
               stdout=subprocess.PIPE, check=True, timeout=120)
out = {"reference": grade()}
original_csv = table.read_bytes()
wb = openpyxl.load_workbook(book)
titles = wb.sheetnames
before = cells(wb)
assert len(titles) == 2 and all(s.title in s["A1"].value for s in wb)
assert all("!" not in value for sheet in before for _, kind, value in sheet if kind == "f")

for s in wb:
    s.title = s.title.replace("_", " ")
wb.save(book)
renamed = openpyxl.load_workbook(book)
assert all(a != b for a, b in zip(titles, renamed.sheetnames))
assert cells(renamed) == before and table.read_bytes() == original_csv
out["title_spaces"] = grade()

for s, title in zip(renamed, titles):
    s.title = title
renamed.save(book)
assert cells(openpyxl.load_workbook(book)) == before
out["titles_restored"] = grade()

# Negative control, beyond the implementation's 1% arithmetic tolerance.
with table.open(newline="") as stream:
    rows = list(csv.reader(stream))
assert rows[0][-1] == "capital_requirement_usd"
rows[1][-1] = format(Decimal(rows[1][-1]) * Decimal("1.02"), ".2f")
with table.open("w", newline="") as stream:
    csv.writer(stream).writerows(rows)
out["capital_plus_two_percent"] = grade()
table.write_bytes(original_csv)
print(json.dumps(out, sort_keys=True))
