import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import discover, summary
from pinned import locked
from python_run import classify


class Checks(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name).resolve()
        for name in ("alpha", "beta"):
            folder = self.root / "tasks" / name
            (folder / "tests").mkdir(parents=True)
            (folder / "solution").mkdir()
            for filename in (
                "task.toml",
                "tests/test_solution.py",
                "solution/solution.py",
            ):
                (folder / filename).touch()

    def git(self, *args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                self.root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            text=True,
        ).strip()

    def test_select_changed(self):
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")
        sha = self.git("rev-parse", "HEAD")
        (self.root / "tasks/alpha/tests/test_solution.py").write_text("pass")
        self.git("commit", "-qam", "edit")
        paths, unsupported = discover(self.root, "tasks", sha)
        self.assertEqual([p.name for p in paths], ["alpha"])
        self.assertEqual(unsupported, [])
        self.assertEqual(
            discover(self.root, "tasks", self.git("rev-parse", "HEAD")), ([], [])
        )

    def test_boundaries(self):
        for root, base in [("../other", ""), ("tasks", "--help")]:
            with self.assertRaises(ValueError):
                discover(self.root, root, base)
        (self.root / "tasks/beta/solution/solution.py").unlink()
        self.assertEqual(
            discover(self.root, "tasks", "")[1], [dict(id="beta", state="unsupported")]
        )

    def test_policy(self):
        with patch.dict(
            os.environ,
            {
                "GITHUB_OUTPUT": str(self.root / "outputs"),
                "GITHUB_STEP_SUMMARY": str(self.root / "summary"),
            },
        ):
            rows = [dict(id="alpha", state="repeat", repeat_flags=["discard"])]
            self.assertFalse(summary(rows, self.root / "scores.json", "advisory"))
            self.assertTrue(summary(rows, self.root / "scores.json", "strict"))
            self.assertIn("alerts=1", (self.root / "outputs").read_text())
            self.assertIn("alpha", (self.root / "summary").read_text())
            self.assertTrue(
                summary(
                    [dict(id="beta", state="error")],
                    self.root / "scores.json",
                    "advisory",
                )
            )

    def test_bad_reference_takes_priority(self):
        self.assertEqual(
            classify(dict(reference=0, repeat_flags=["discard"])), "control"
        )

    def test_lock(self):
        self.assertEqual(len(locked()["tasks"]), 100)
