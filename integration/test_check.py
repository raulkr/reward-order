import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import discover, summary, run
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

    def test_incomplete_and_unsupported_do_not_count_as_clean(self):
        rows = [
            {"id": "alpha", "state": "control"},
            {"id": "beta", "state": "unsupported"},
        ]
        with patch.dict(os.environ, {}, clear=True):
            dest = self.root / "report.json"
            self.assertFalse(summary(rows, dest, "advisory"))
            self.assertTrue(summary(rows, dest, "strict"))
            report = json.loads(dest.read_text())["summary"]
            self.assertEqual((report["incomplete"], report["alerts"]), (2, 0))
            self.assertEqual(report["verdict"], "incomplete")

    def test_unchanged_tree_skips_build_and_reports_no_changes(self):
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")
        out = self.root / "result"
        opts = SimpleNamespace(
            mode="tasks",
            workspace=self.root,
            tasks="tasks",
            base=self.git("rev-parse", "HEAD"),
            out=out,
            policy="strict",
            build=True,
        )
        with patch.dict(os.environ, {}, clear=True), patch("check.build") as build:
            self.assertFalse(run(opts))
            build.assert_not_called()
        report = json.loads((out / "report.json").read_text())
        self.assertEqual(report["tasks"], [])
        self.assertEqual(report["summary"]["verdict"], "no_changes")

    def test_all_families_route_through_holdout_all(self):
        # Verify orchestration and report handling without downloading or scoring tasks.
        out = self.root / "full"
        opts = SimpleNamespace(
            mode="holdout-all",
            out=out,
            jobs=2,
            inputs=self.root,
            gym_source=self.root,
            dbt_source=self.root,
            policy="advisory",
            build=False,
        )
        counts = {}

        def collect(rows, inputs, path, source, jobs):
            counts[path.name] = len(rows)

        with (
            patch.dict(os.environ, {}, clear=True),
            patch("check.selected", return_value=[self.root]),
            patch("check.batch", return_value=[]),
            patch("check.check") as check_input,
            patch("check.sql", side_effect=collect),
            patch("check.gym", side_effect=collect),
            patch("combine.observations", return_value=[{"id": "a", "state": "error"}]),
        ):
            self.assertTrue(run(opts))
            self.assertEqual(counts, {"gym": 6, "dbt": 17})
            self.assertEqual(check_input.call_count, 23)
        report = json.loads((out / "report.json").read_text())
        self.assertEqual(report["summary"]["verdict"], "incomplete")

    def test_lock(self):
        self.assertEqual(len(locked()["tasks"]), 100)
