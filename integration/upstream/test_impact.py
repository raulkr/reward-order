"""Exercise the upstream scanner offline. No public archives or Docker required."""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import impact


class CatalogTests(unittest.TestCase):
    def test_published_profiles_cover_each_attempt_once(self):
        rows = impact.load("roster.json")
        self.assertEqual(len(rows), 1000)
        self.assertEqual(len({r["trial"] for r in rows}), len(rows))
        counts = Counter((r["benchmark"], r["task"], r["digest"]) for r in rows)
        tasks, attempts = Counter(), Counter()
        for profile in impact.PROFILES:
            for task, (digest, old, head, kind) in impact.catalogs(profile).items():
                n = counts.pop((profile, task, digest))
                route, differences = impact.classify(old, head, head, kind)
                self.assertEqual(bool(differences), route != "unchanged")
                tasks[route] += 1
                attempts[route] += n
        self.assertFalse(counts)
        self.assertEqual(tasks, {"unchanged": 103, "connection-only": 36,
                                 "judge-required": 1, "ready": 13})
        self.assertEqual(attempts, {"unchanged": 144, "connection-only": 216,
                                    "judge-required": 2, "ready": 638})

    def test_unknown_file_does_not_inherit_approval(self):
        old, approved = {"tests/t": "old"}, {"tests/t": "new"}
        extra = {**approved, "tests/fixture": "new"}
        for kind in ("connection-only", "docker"):
            self.assertEqual(impact.classify(old, approved, extra, kind),
                             ("unreviewed-tree", ["tests/fixture", "tests/t"]))
        self.assertEqual(impact.classify(old, approved, approved, "unsupported")[0],
                         "unreviewed-tree")


class FixtureTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output([
            "git", "-C", str(self.repo), "-c", "user.name=Fixture",
            "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgSign=false",
            "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false", *args,
        ], text=True).strip()

    def snapshot(self):
        self.git("add", ".")
        self.git("commit", "-qm", "local fixture")
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "benchmark"
        self.tests = self.repo / "tasks/demo/tests"
        self.tests.mkdir(parents=True)
        self.git("init", "-q")
        (self.tests / "old").write_bytes(b"old")
        (self.tests / "rule").write_bytes(b"before")
        self.old = self.snapshot()
        (self.tests / "old").unlink()
        (self.tests / "rule").write_bytes(b"after")
        (self.tests / "data").mkdir()
        (self.tests / "data/new case").write_bytes(b"\0\xff")
        (self.tests.parent / "instruction.md").write_text("Other change")
        self.new = self.snapshot()
        base = {"tests/old": sha256(b"old").hexdigest(),
                "tests/rule": sha256(b"before").hexdigest()}
        head = {"tests/data/new case": sha256(b"\0\xff").hexdigest(),
                "tests/rule": sha256(b"after").hexdigest()}
        roster = [dict(benchmark="data-eng-bench", task=t, digest=t, trial=i)
                  for i, t in enumerate(["demo"] * 4 + ["gone"])]
        catalog = {t: (t, base, head, "docker") for t in ("demo", "gone")}
        for name, value in [("catalogs", catalog), ("load", roster)]:
            p = patch.object(impact, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def scan(self, ref="HEAD", folder="tasks"):
        return impact.scan(self.repo, ref, folder, "data-eng-bench")

    def test_commit_content_and_missing_task(self):
        (self.tests / "rule").write_bytes(b"unstaged")
        result = self.scan()
        self.assertEqual(result["commit"], self.new)
        self.assertEqual(result["attempts"], 5)
        demo, gone = result["tasks"]
        self.assertEqual((demo["route"], demo["attempts"]), ("ready", 4))
        self.assertEqual(demo["changed"], ["tests/data/new case", "tests/old", "tests/rule"])
        self.assertEqual(gone["route"], "missing")
        self.assertEqual(self.scan(self.old)["tasks"][0]["route"], "unchanged")

    def test_unrecognized_tree_skips_download_and_execution(self):
        (self.tests / "extra").write_text("new")
        self.snapshot()
        result = self.scan()
        self.assertEqual(result["tasks"][0]["route"], "unreviewed-tree")
        with patch.dict(sys.modules, {"fetch": None}):
            self.assertEqual(impact.replay(result, self.repo, self.root), [])

    def test_invalid_inputs(self):
        for ref, folder in [("main", "tasks"), ("HEAD", "../tasks"), ("HEAD", "other")]:
            with self.subTest(ref=ref, folder=folder), self.assertRaises(ValueError):
                self.scan(ref, folder)
        (self.tests / "link").symlink_to("rule")
        self.snapshot()
        with self.assertRaises(ValueError):
            self.scan()

    def invoke(self, replay=False):
        dest, outputs, summary = [self.root / n for n in ("json", "outputs", "summary")]
        argv = ["impact.py", "data-eng-bench", str(self.repo), str(dest)]
        if replay:
            argv.append("--replay")
        env = {"GITHUB_OUTPUT": str(outputs), "GITHUB_STEP_SUMMARY": str(summary)}
        previous = os.umask(0o077)
        try:
            with patch.object(sys, "argv", argv), patch.dict(os.environ, env), redirect_stdout(StringIO()):
                impact.main()
        finally:
            os.umask(previous)
        report = json.loads(dest.read_text())
        for k, v in report["summary"].items():
            self.assertIn(f"{k}={v}", outputs.read_text().splitlines())
        return report, summary.read_text()

    def test_scan_only_does_not_execute(self):
        with patch.object(impact, "replay") as run:
            report, summary = self.invoke()
            run.assert_not_called()
        self.assertNotIn("pairs", report)
        self.assertIn("Scan only", summary)
        self.assertEqual(report["summary"]["eligible"], 4)
        self.assertEqual(report["summary"]["paired"], 0)

    def test_both_directions_and_exclusions(self):
        rows = [dict(task="demo", status="paired", delta=d) for d in (-1, 0, 1)]
        rows.append(dict(task="demo", status="baseline-mismatch", delta=None))
        with patch.object(impact, "replay", return_value=rows):
            report, summary = self.invoke(replay=True)
        self.assertEqual(report["summary"], dict(attempts=5, changed_tasks=2, eligible=4,
                                                 paired=3, gained=1, lost=1, unpaired=1))
        self.assertIn("| demo | 3 | 4 | ready |", summary)
        self.assertIn("| demo | 3 | 1 | 1 | 1 |", summary)


if __name__ == "__main__":
    unittest.main()
