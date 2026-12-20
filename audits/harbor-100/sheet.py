"""Prepare one SpreadsheetBench Verified control in an isolated container.

Only the worksheet member changes. Formula caches, shared strings, styles and
unrelated XML are preserved. No cell names, contents or formulas leave prepare().
"""

import csv
import json
import posixpath
import re
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter, range_boundaries

OUTPUT = Path("/app/output")
WRONG = "AUDIT INCORRECT VALUE"
PREFIX = rb"(?P<prefix>(?:[\w.-]+:)?)"


def _positions(text, first):
    # A few release ranges use one unmatched apostrophe, or omit the end column.
    for item in next(csv.reader([text], quotechar=chr(39), skipinitialspace=True)):
        item = item.strip().strip("'")
        name, bang, addr = item.partition("!")
        if not bang:
            name, addr = first, item
        name = name.strip("'")
        addr = addr.strip("'").replace("$", "").upper()
        addr = re.sub(r"^([A-Z]+)(\d+):(\d+)$", r"\1\2:\1\3", addr)
        yield name, range_boundaries(addr)


def _contains(bounds, row, col):
    left, top, right, bottom = bounds
    return (left or 1) <= col <= (right or 16384) and (top or 1) <= row <= (bottom or 1048576)


def _sheet_paths(archive):
    relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    paths = {
        r.get("Id"): posixpath.normpath(posixpath.join("xl", r.get("Target"))).lstrip("/")
        for r in relations
        if r.get("Type", "").endswith("/worksheet")
    }
    mapping = {}
    for el in ET.fromstring(archive.read("xl/workbook.xml")).findall("{*}sheets/{*}sheet"):
        rid = next(v for k, v in el.attrib.items() if k.endswith("}id"))
        if rid in paths:
            mapping[el.get("name")] = paths[rid]
    return mapping


def _target(archive, positions):
    paths = _sheet_paths(archive)
    blank_strings = set()
    if "xl/sharedStrings.xml" in archive.namelist():
        strings = ET.fromstring(archive.read("xl/sharedStrings.xml"))
        blank_strings = {
            str(i) for i, item in enumerate(strings) if not "".join(item.itertext()).strip()
        }
    best = None
    blank = None
    has_data = False
    for name, bounds in _positions(positions, next(iter(paths))):
        path = paths[name]
        sheet = ET.fromstring(archive.read(path))
        # Avoid overwriting a merged region or an array-formula result.
        blocked = [range_boundaries(el.get("ref")) for el in sheet.findall(".//{*}mergeCell")]
        for formula in sheet.findall(".//{*}f"):
            if formula.get("t") in ("array", "dataTable") and formula.get("ref"):
                area = range_boundaries(formula.get("ref"))
                if area[:2] != area[2:] or formula.get("t") == "dataTable":
                    blocked.append(area)
        # A fully blank target after the last populated row can receive a
        # sentinel, but clearing it would prove nothing.
        left, top = bounds[:2]
        rows = sheet.findall("{*}sheetData/{*}row")
        if left and top and not blocked and top > max((int(r.get("r")) for r in rows), default=0):
            blank = path, get_column_letter(left) + str(top), "blank"
        for c in sheet.findall("{*}sheetData/{*}row/{*}c"):
            coord = c.get("r")
            if not coord:
                continue
            row, col = coordinate_to_tuple(coord)
            if not _contains(bounds, row, col) or any(_contains(b, row, col) for b in blocked):
                continue
            f = c.find("{*}f")
            fmt = c.get("t")
            v = (c.findtext("{*}v") or "").strip()
            if fmt == "inlineStr":
                v = "".join(i.text or "" for i in c.findall(".//{*}t")).strip()
            if not v or fmt == "e" or (fmt == "s" and v in blank_strings):
                continue
            has_data = True
            if f is not None and f.get("ref") and f.get("t") != "array":
                continue  # Do not orphan dependent cells by deleting a shared anchor.
            kind = "literal" if f is None else "shared" if f.get("t") == "shared" else "formula"
            rank = {"literal": 0, "formula": 1, "shared": 2}[kind]
            if best is None or rank < best[0] or rank == 2 == best[0]:
                best = (rank, path, coord, kind)
            if not rank:
                return best[1:]
    if best is None and blank and not has_data:
        return blank
    if best is None:
        raise ValueError("No nonempty, independently editable target in declared ranges")
    return best[1:]


def _color(xml):
    # Tab colour is workbook presentation only. Do not reserialize cell data.
    start = re.search(rb"<" + PREFIX + rb"worksheet\b[^>]*>", xml)
    if not start:
        raise ValueError("Missing worksheet XML")
    p = start["prefix"]
    prop = re.search(rb"<" + re.escape(p) + rb"sheetPr\b[^>]*>", xml)
    tint = b"FF216FA0" if b"FF216FA0" not in xml else b"FF863455"
    color = b"<" + p + b'tabColor rgb="' + tint + b'"/>'
    end_tag = b"</" + p + b"sheetPr>"
    if prop is None:
        return xml[: start.end()] + b"<" + p + b"sheetPr>" + color + end_tag + xml[start.end() :]
    if prop[0].endswith(b"/>"):
        return xml[: prop.end() - 2] + b">" + color + end_tag + xml[prop.end() :]
    old = re.search(
        rb"<" + re.escape(p) + rb"tabColor\b[^>]*(?:/>|>\s*</" + re.escape(p) + rb"tabColor>)", xml
    )
    if old:
        return xml[: old.start()] + color + xml[old.end() :]
    return xml[: prop.end()] + color + xml[prop.end() :]


def _edit(xml, coord, mode):
    # Keep the cell's reference and style. A blank cell has no value or formula.
    pattern = (
        rb"<"
        + PREFIX
        + rb"c\b(?=[^>]*\br=[\"']"
        + coord.encode()
        + rb"[\"'])([^>]*)>.*?</(?P=prefix)c>"
    )
    match = re.search(pattern, xml, re.DOTALL)
    if match is None:
        raise ValueError("Selected cell has no ordinary worksheet representation")
    p = match["prefix"]
    style = re.search(rb'\bs=["\']\d+["\']', match[2])
    cell = b"<" + p + b'c r="' + coord.encode() + b'"' + (b" " + style[0] if style else b"")
    if mode == "wrong":
        cell += b' t="inlineStr"><%sis><%st>%s</%st></%sis></%sc>' % (p, p, WRONG.encode(), p, p, p)
    else:
        cell += b"/>"
    return xml[: match.start()] + cell + xml[match.end() :]


def _append_marker(xml, coord):
    row, _ = coordinate_to_tuple(coord)
    close = re.search(rb"</" + PREFIX + rb"sheetData>", xml)
    p = close["prefix"].decode()
    snippet = (
        f'<{p}row r="{row}"><{p}c r="{coord}" t="inlineStr"><{p}is>'
        f"<{p}t>{WRONG}</{p}t></{p}is></{p}c></{p}row>"
    ).encode()
    xml = xml[: close.start()] + snippet + xml[close.start() :]
    dim = re.search(rb'<(?:[\w.-]+:)?dimension\b[^>]*\bref="([^"]+)"', xml)
    if dim:
        left, top, right, _ = range_boundaries(dim[1].decode())
        _, col = coordinate_to_tuple(coord)
        extent = (
            f"{get_column_letter(min(left, col))}{top}:{get_column_letter(max(right, col))}{row}"
        )
        xml = xml[: dim.start(1)] + extent.encode() + xml[dim.end(1) :]
    return xml


def prepare(tests: Path, mode: str) -> dict:
    if mode not in ("reference", "equivalent", "wrong", "boundary"):
        raise ValueError("Expected reference, equivalent, wrong or boundary")
    cfg = json.loads((tests / "config.json").read_text())
    task_id = str(cfg["id"])
    if not re.fullmatch(r"[A-Za-z0-9_-]+", task_id):
        raise ValueError("Unexpected spreadsheet task identifier")
    count = int(cfg.get("num_test_cases", 1))
    OUTPUT.mkdir(exist_ok=True, parents=True)
    info = {
        "workbooks": count,
        "tab_colors_changed": 0,
        "cells_changed": 0,
        "blank_ranges": 0,
        "formula_targets": 0,
        "shared_formula_targets": 0,
    }
    for index in range(1, count + 1):
        stem = f"{index}_{task_id}"
        src = tests / "answer_files" / (stem + "_answer.xlsx")
        dst = OUTPUT / (stem + "_output.xlsx")
        if mode == "reference":
            shutil.copyfile(src, dst)
            continue
        with ZipFile(src) as archive:
            if mode == "equivalent":
                paths = _sheet_paths(archive)
                name, _ = next(_positions(cfg["answer_position"], next(iter(paths))))
                path = paths[name]
                new_xml = _color(archive.read(path))
                info["tab_colors_changed"] += 1
            else:
                path, coord, kind = _target(archive, cfg["answer_position"])
                if kind == "blank":
                    info["blank_ranges"] += 1
                    if mode == "boundary":
                        shutil.copyfile(src, dst)
                        continue
                    new_xml = _append_marker(archive.read(path), coord)
                else:
                    new_xml = _edit(archive.read(path), coord, mode)
                info["cells_changed"] += 1
                info["formula_targets"] += int(kind in ("formula", "shared"))
                info["shared_formula_targets"] += int(kind == "shared")
            if new_xml == archive.read(path):
                raise ValueError("Control made no change")
            ET.fromstring(new_xml)
            with ZipFile(dst, "w") as result:
                for entry in archive.infolist():
                    content = new_xml if entry.filename == path else archive.read(entry)
                    result.writestr(entry, content)
    info["no_op"] = mode != "reference" and not (
        info["tab_colors_changed"] or info["cells_changed"]
    )
    return info
