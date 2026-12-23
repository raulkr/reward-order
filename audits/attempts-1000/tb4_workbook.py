"""Check the one rejected fin-saccr-rwa workbook, using the pinned Harbor archive.

Usage: python3 tb4_workbook.py /path/to/private/cache
Public source: https://github.com/harbor-framework/terminal-bench/tree/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/fin-saccr-rwa
See instruction.md line 28 and tests/checks.py lines 131–153, 563–581.

This case-specific check resolves direct ID references and compares cached values.
It neither runs workbook code nor independently recalculates the financial model.
"""

import argparse
import csv
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import tarfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

TRIAL = "0198c396-102f-5639-8460-e7685955830b"
PIN = "929ad0e504f5346755a278054c5304296dab777848737e2122f00402e3a4b535"
DIGEST = "sha256:38095e449bc3eccc2bdc0b61c0899f0d6dad547d3705951c054d9d65ba732e74"
CHECK = "test_workbook_every_trade_id_appears_in_its_sheet"


def require(condition, stage):
    if not condition:
        raise ValueError("Unexpected evidence at " + stage)


def read(tf, path):
    members = [m for m in tf if m.name == path]
    require(len(members) == 1 and members[0].isfile() and members[0].size < 2 << 20, path)
    return tf.extractfile(members[0]).read()


def xml(book, name):
    info = book.getinfo("xl/" + name)
    require(info.file_size < 1 << 20, "XML size")
    data = book.read(info)
    require(b"<!DOCTYPE" not in data and b"<!ENTITY" not in data, "XML declaration")
    root = ET.fromstring(data)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    return root


def cells(book):
    rels = {r.get("Id"): r.get("Target") for r in xml(book, "_rels/workbook.xml.rels")}
    sheets = {}
    for sheet in xml(book, "workbook.xml").findall(".//sheet"):
        rid = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        require(sheet.get("state", "visible") == "visible", "visible sheets")
        rows = xml(book, rels[rid]).findall(".//c")
        require(all(c.get("t") != "e" for c in rows), "no cached errors")
        sheets[sheet.get("name")] = {c.get("r"): c for c in rows}
    return sheets


def verify(folder):
    with (Path(folder) / (TRIAL + ".tgz")).open("rb") as handle:
        data = handle.read((32 << 20) + 1)
    require(sha256(data).hexdigest() == PIN, "archive SHA-256")
    with tarfile.open(fileobj=BytesIO(data), mode="r:gz") as tf:
        require(json.loads(read(tf, "lock.json"))["task"]["digest"] == DIGEST, "digest")
        require(float(read(tf, "verifier/reward.txt")) == 0, "reward")
        tests = json.loads(read(tf, "verifier/ctrf.json"))["results"]["tests"]
        failed = [t for t in tests if t["status"] != "passed"]
        require(len(tests) == 24 and len(failed) == 1 and failed[0]["name"] == CHECK
                and failed[0]["status"] == "failed", "single failed criterion")
        portfolio = list(csv.DictReader(StringIO(read(tf, "artifacts/app/inputs/portfolio.csv").decode())))
        results = list(csv.DictReader(StringIO(read(tf, "artifacts/app/output/sa_ccr_results.csv").decode())))
        body = read(tf, "artifacts/app/output/sa_ccr_workings.xlsx")

    with ZipFile(BytesIO(body)) as book:
        sheets = cells(book)
        strings = ["".join(si.itertext()) for si in xml(book, "sharedStrings.xml")]

    def value(cell):
        raw = cell.findtext("v")
        return strings[int(raw)] if cell.get("t") == "s" else raw

    inputs = sheets.pop("Inputs")
    require(len(results) == len(sheets) == 2, "netting sets")
    totals = dict(criteria=len(tests), failures=len(failed), references=0, trades=0,
                  absent_from_literal_search=0, trade_formulas=0, matching_totals=0)
    for row in results:
        cp = row["counterparty_id"]
        sheet = sheets[cp]
        expected = {r["trade_id"] for r in portfolio if r["counterparty_id"] == cp}
        literal = [c.findtext("f") or value(c) or "" for c in sheet.values()]
        totals["absent_from_literal_search"] += sum(
            not any(tid in s for s in literal) for tid in expected
        )
        seen = set()
        for addr, cell in sheet.items():
            if not re.fullmatch(r"A(?:[89]|1[0-5])", addr):
                continue
            match = re.fullmatch(r"Inputs!\$A\$(\d+)", cell.findtext("f", ""))
            if not match:
                continue
            target = inputs["A" + match[1]]
            require(target.find("f") is None and value(target) == value(cell), "cached ID")
            seen.add(value(target))
            totals["references"] += 1
            for col in "PQRS":
                field = sheet[col + addr[1:]]
                require(field.findtext("f") and Decimal(value(field)).is_finite(), "working")
                totals["trade_formulas"] += 1
        require(seen == expected, "complete trade coverage per netting set")
        totals["trades"] += len(seen)
        for field, col in zip(("ead_usd", "rwa_usd", "capital_requirement_usd"), "BDF"):
            require(Decimal(value(sheet[col + "4"])).quantize(Decimal(".01")) == Decimal(row[field]),
                    "summary reconciliation")
            totals["matching_totals"] += 1
    require(totals["references"] == 15 and totals["trades"] == len(portfolio) and totals["absent_from_literal_search"] > 0,
            "literal search misses present IDs")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    print(json.dumps(verify(parser.parse_args().cache), sort_keys=True))
