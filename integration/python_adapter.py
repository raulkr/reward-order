"""Run the v0.5.0 return-value probes in disposable offline containers.

UnitSyn supplies the answer as a file. Adapt its location and packaging only.
No target Python module or test script is loaded in the runner process.
"""

import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

RULES = Path(__file__).resolve().parents[1] / "audits" / "graders-100"
HEREDOC = b"cat > /workspace/solution.py << 'EOF'\n"
IMAGE = "reward-order:mutate"
DEFAULTS = {
    "reference",
    "roundtrip",
    "error",
    "discard",
    "shorter",
    "offset",
    "reverse",
    "scalar",
}
EVENTS = {
    "still_populated",
    "became_empty",
    "table_plus_100",
    "array_plus_100",
    "missing_table_values",
    "missing_array_values",
    "blank_axes",
    "blank_figure",
    "missing_plot",
    "raised",
    "discard",
    "scalar",
    "text",
    "tuple",
    "sequence",
    "field",
    "order",
    "number",
    "row",
    "table_order",
    "table_values",
    "array_length",
    "array_order",
    "array_values",
    "plot_artist",
    "plot_label",
}


def _stage(task, dest):
    """Copy the two original verifier files and original source to the adapter."""
    if task.is_symlink() or not task.is_dir():
        raise RuntimeError("Expected a regular task directory")
    for sub in ("tests", "solution"):
        if (task / sub).is_symlink() or not (task / sub).is_dir():
            raise RuntimeError("Missing or linked task subdirectory")
        (dest / sub).mkdir()
    unit = (task / "solution/solution.py").is_file()
    script = "test_solution.py" if unit else "test_outputs.py"
    if {f.name for f in (task / "tests").iterdir()} != {"test.sh", script}:
        raise RuntimeError("Unsupported Python verifier layout")

    def read(rel):
        file = task / rel
        if file.is_symlink() or not file.is_file() or file.stat().st_size > 2_000_000:
            raise RuntimeError("Missing, linked or oversized Python input")
        return file.read_bytes()

    for file in ("tests/test.sh", "tests/" + script):
        (dest / file).write_bytes(read(file))
    if unit:
        source = read("solution/solution.py")
        if HEREDOC in source or b"EOF" in source.splitlines():
            raise RuntimeError("Ambiguous UnitSyn source delimiter")
        script = (
            HEREDOC + source + (b"" if source.endswith(b"\n") else b"\n") + b"EOF\n"
        )
    else:
        script = read("solution/solve.sh")
        if script.count(HEREDOC) != 1 or b"\nEOF\n" not in script:
            raise RuntimeError("Unsupported BigCodeBench answer layout")
    (dest / "solution/solve.sh").write_bytes(script)
    # Linux bind mounts preserve the runner UID. The container drops all
    # capabilities, so it needs explicit read/traverse access. The outer
    # TemporaryDirectory stays private to the runner user.
    dest.chmod(0o755)
    for item in dest.rglob("*"):
        item.chmod(0o755 if item.is_dir() else 0o644)
    return unit


def _counts(d, names):
    return (
        isinstance(d, dict)
        and d.keys() <= names
        and all(type(n) is int and n >= 0 for n in d.values())
    )


def _checked(raw, modes):
    """Permit only expected labels and counters in a published record."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise TypeError()
    allowed = (
        [set(modes)] if modes else [DEFAULTS, DEFAULTS | {"erase_plot", "erase_labels"}]
    )
    if set(data) not in allowed:
        raise ValueError()
    for row in data.values():
        reward = row["reward"]
        if reward is None:
            if set(row) != {"reward", "reason"} or row["reason"] not in (
                "timeout",
                "no reward",
            ):
                raise ValueError()
        elif (
            type(reward) is not int
            or reward not in (0, 1)
            or set(row) != {"reward", "events", "tests"}
            or not _counts(row["events"], EVENTS)
            or not _counts(
                row["tests"], {"passed", "failed", "skipped", "error", "errors"}
            )
            or not row["tests"]
            or (reward == 1 and not row["tests"].get("passed"))
        ):
            raise ValueError()
    return data


def _invoke(inputs, unit, modes=()):
    name = "reward-order-" + uuid.uuid4().hex
    cmd = [
        "docker",
        "run",
        "--rm",
        "--name",
        name,
        "--network",
        "none",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "1350m",
        "--cpus",
        "1.5",
        "--pids-limit",
        "175",
        "--log-driver",
        "none",
        "-e",
        "PYTHONPATH=/workspace:/probe",
        "-v",
        f"{inputs}:/inputs:ro",
        "-v",
        f"{RULES / 'probe.py'}:/probe/probe.py:ro",
        "-v",
        f"{RULES / 'change.py'}:/probe/change.py:ro",
        IMAGE,
    ]
    if unit:
        cmd.extend(
            [
                "sh",
                "-ec",
                'rmdir /app && ln -s /workspace /app && exec python /probe/probe.py "$@"',
                "adapter",
            ]
        )
    else:
        cmd.extend(["python", "/probe/probe.py"])
    try:
        p = subprocess.run(
            [*cmd, *modes],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=40 + 65 * (len(modes) or 10),
        )
    except subprocess.TimeoutExpired:
        subprocess.run(
            ["docker", "rm", "-f", name], capture_output=True, timeout=30, check=False
        )
        raise RuntimeError("Python probe container timed out") from None
    if p.returncode:
        raise RuntimeError("Python probe container exited without a complete record")
    try:
        return _checked(p.stdout, modes)
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("Unexpected Python probe output") from None


def _recheck(scores):
    # Keep the frozen scripts' flat imports (choose and run) out of the caller.
    p = subprocess.run(
        [
            sys.executable,
            "-IB",
            "-c",
            (
                "import json,sys; sys.path.insert(0,sys.argv[1]); import recheck; "
                "r=json.load(sys.stdin); print(json.dumps([recheck.select(r),recheck.todo(r)]))"
            ),
            str(RULES),
        ],
        check=False,
        input=json.dumps(scores),
        text=True,
        capture_output=True,
        timeout=15,
    )
    if p.returncode:
        raise RuntimeError("Could not apply frozen repeat policy")
    return json.loads(p.stdout)


def evaluate(task: Path, out: Path) -> dict:
    """Replay one supported task, returning only v0.5.0 probe observations."""
    with tempfile.TemporaryDirectory(dir=out.resolve()) as scratch:
        inputs = Path(scratch) / "inputs"
        inputs.mkdir()
        unit = _stage(task, inputs)
        first = _invoke(inputs, unit)
        flags, modes = _recheck(first)
        second = _invoke(inputs, unit, modes) if modes else {}
        repeated = _recheck(second)[0] if second else []

        # Match the conditions and repeats in graders-100/replay.sh.
        followups = {}
        chart = first.get("erase_plot", {})
        if chart.get("reward") == 1 and chart.get("events"):
            for mode in ("blank_plot", "confirm_empty"):
                followups[mode] = [_invoke(inputs, unit, [mode])[mode]]
        offset = first["offset"]
        if offset["reward"] == 1 and set(offset.get("events", {})) & {
            "table_values",
            "array_values",
        }:
            for mode in ("missing_numbers", "large_offset"):
                followups[mode] = [
                    _invoke(inputs, unit, [mode])[mode] for _ in range(2)
                ]
        if not any(v.get("events") for v in first.values()):
            followups["entry_check"] = [
                _invoke(inputs, unit, ["entry_check"])["entry_check"]
            ]

    records = [
        *first.values(),
        *second.values(),
        *(r for seq in followups.values() for r in seq),
    ]
    return {
        "first": first,
        "second": second,
        "flags": flags,
        "repeat_flags": [op for op in flags if op in repeated],
        "followups": followups,
        "reference": first["reference"]["reward"],
        "roundtrip": first["roundtrip"]["reward"],
        "attempts": len(records),
        "partial": any(r["reward"] is None for r in records),
    }
