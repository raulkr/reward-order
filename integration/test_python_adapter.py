"""Adapter tests using only generated examples. Set RO_DOCKER_TEST=1 for live Docker."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import python_adapter as adapter
else:
    import python_adapter as adapter


def score(event=None, reward=1):
    return {
        "reward": reward,
        "events": {event: 1} if event else {},
        "tests": {"passed" if reward else "failed": 1},
    }


class PythonAdapterTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def example(self, unit=True):
        d = self.root / ("unit" if unit else "complete")
        (d / "solution").mkdir(parents=True)
        (d / "tests").mkdir()
        source = b"def times_two(x):\n    return x * 2\n"
        if unit:
            (d / "solution/solution.py").write_bytes(source)
        else:
            (d / "solution/solve.sh").write_bytes(adapter.HEREDOC + source + b"EOF\n")
        test = "test_solution.py" if unit else "test_outputs.py"
        dest = "/app" if unit else "/workspace"
        (d / "tests/test.sh").write_text(f"""#!/bin/bash
cd {dest} || exit 1
if pytest /tests/{test} -q; then
    echo 1 > /logs/verifier/reward.txt
else
    echo 0 > /logs/verifier/reward.txt
fi
""")
        (d / "tests" / test).write_text(f"""import sys
sys.path.insert(0, '{dest}')
from solution import times_two

def test_positive():
    assert times_two(1) > 0
""")
        return d

    def test_staging_preserves_inputs(self):
        for unit in (False, True):
            src = self.example(unit)
            out = self.root / (src.name + "_staged")
            out.mkdir()
            self.assertEqual(adapter._stage(src, out), unit)
            for item in [out, *out.rglob("*")]:
                # Readable across the Linux bind mount without CAP_DAC_OVERRIDE.
                self.assertEqual(item.stat().st_mode & 7, 5 if item.is_dir() else 4)
            for test in (src / "tests").iterdir():
                self.assertEqual(
                    test.read_bytes(), (out / "tests" / test.name).read_bytes()
                )
        self.assertEqual(
            (self.root / "complete_staged/solution/solve.sh").read_bytes(),
            (self.root / "unit_staged/solution/solve.sh").read_bytes(),
        )

    def test_reject_linked_source(self):
        src = self.example()
        file = src / "solution/solution.py"
        file.unlink()
        file.symlink_to(src / "tests/test_solution.py")
        with self.assertRaises(RuntimeError):
            adapter.evaluate(src, self.root)

    def test_suppresses_unexpected_data(self):
        for row in (score("unrecognized event"), {**score(), "log": "private"}):
            with self.assertRaises(ValueError):
                adapter._checked(json.dumps({"reference": row}), ["reference"])

    def test_repeat_and_followups(self):
        first = {k: score() for k in adapter.DEFAULTS}
        first["offset"] = score("table_values")
        first["erase_plot"] = score("plot_artist")
        first["erase_labels"] = {"reward": None, "reason": "timeout"}

        def run(_inputs, _unit, modes=()):
            if not modes:
                return first
            return {
                name: (score("table_values") if name == "offset" else score())
                for name in modes
            }

        with patch.object(adapter, "_invoke", side_effect=run):
            d = adapter.evaluate(self.example(), self.root)
        self.assertEqual(set(d["flags"]), {"erase_plot", "offset"})
        self.assertEqual(d["repeat_flags"], ["offset"])
        self.assertIn("omit_plot", d["second"])
        self.assertEqual(
            {m: len(rows) for m, rows in d["followups"].items()},
            {
                "missing_numbers": 2,
                "large_offset": 2,
                "blank_plot": 1,
                "confirm_empty": 1,
            },
        )
        self.assertTrue(d["partial"])
        self.assertEqual(d["attempts"], 21)

    def test_no_events_uses_entry_check(self):
        with patch.object(
            adapter,
            "_invoke",
            side_effect=[
                {k: score() for k in adapter.DEFAULTS},
                {"entry_check": score(reward=0)},
            ],
        ):
            d = adapter.evaluate(self.example(), self.root)
        self.assertEqual(d["followups"]["entry_check"], [score(reward=0)])
        self.assertEqual(d["attempts"], 9)
        self.assertEqual(d["flags"], [])

    @unittest.skipUnless(
        os.getenv("RO_DOCKER_TEST") == "1", "Requires reward-order:mutate"
    )
    def test_live_docker(self):
        for unit in (True, False):
            result = adapter.evaluate(self.example(unit), self.root)
            self.assertEqual(result["flags"], ["offset", "scalar"])
            self.assertEqual(result["repeat_flags"], result["flags"])
            self.assertFalse(result["partial"])
            self.assertEqual(result["attempts"], 12)
