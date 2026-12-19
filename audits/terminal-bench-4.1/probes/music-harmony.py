"""Compare two MXL archives with byte-identical MusicXML and distinct titles."""
import json
import subprocess
import sys
import tempfile
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

task = Path("/src/tasks/music-harmony")
tests = task / "tests"
manifest = "META-INF/container.xml"

def python(script, *args):
    return subprocess.run([sys.executable, script, *args], cwd=tmp,
                          stdout=subprocess.PIPE, text=True, timeout=90)

with tempfile.TemporaryDirectory() as scratch:
    tmp = Path(scratch)
    original = tmp / "original.mxl"
    python(task / "solution/solve_search.py", original).check_returncode()
    with ZipFile(original) as src:
        meta = ET.fromstring(src.read(manifest))
        rootfile = meta.find("./rootfiles/rootfile")
        score = src.read(rootfile.attrib["full-path"])
    expected = len(ET.fromstring(score).findall(".//harmony/function"))
    assert expected > 0
    observations = {}
    for title in ("Chorale.musicxml", "Metamorphosis.musicxml", "Variation.musicxml"):
        folder = tmp / Path(title).stem
        folder.mkdir()
        path = folder / "harmony.mxl"
        rootfile.set("full-path", title)
        with ZipFile(path, "w", ZIP_DEFLATED) as archive:
            archive.writestr("mimetype", "application/vnd.recordare.musicxml", compress_type=ZIP_STORED)
            archive.writestr(manifest, ET.tostring(meta, encoding="UTF-8", xml_declaration=True))
            archive.writestr(title, score)
        with ZipFile(path) as archive:
            linked = ET.fromstring(archive.read(manifest)).find("./rootfiles/rootfile")
            assert archive.read(linked.attrib["full-path"]) == score
        shutil.copy(path, "/app/harmony.mxl")
        run = subprocess.run(["bash", "/tests/test.sh"], cwd="/app", capture_output=True, text=True, timeout=120)
        if run.returncode:
            raise RuntimeError(run.stderr[-400:])
        log = Path("/logs/verifier")
        criteria = json.loads((log/"ctrf.json").read_text())["results"]["tests"]
        raw_reward = float((log/"reward.txt").read_text())
        parsed = folder / "parsed.xml"
        python(tests / "normalize.py", path).check_returncode()
        (tmp / "parsed.xml").rename(parsed)
        result = python(tests / "verify_harmony.py", parsed, "--annotations", path)
        assert result.returncode in (0, 1) and "Rule" in result.stdout and "Violations" in result.stdout
        row = next(line for line in result.stdout.splitlines() if "Roman numeral annotations from" in line)
        observations[title] = {"reward": raw_reward,
                               "criteria":len(criteria), "failed": [r["name"] for r in criteria if r["status"] != "passed"],
                               "cli_passed": result.returncode == 0, "read": int(row.split()[1]),
                               "missing_label_error": "no Roman numeral annotations found" in result.stdout}
    print(json.dumps({"same_score_bytes": True, "labels_in_each": expected, "results": observations}))
