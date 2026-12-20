"""Optional second check for the Aider Python exercises. No task-specific logic."""

import ast
import copy
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from itertools import islice
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def edits(src):
    """Single-location mutations enumerated in breadth-first order."""
    t = ast.parse(src)
    for i, node in enumerate(ast.walk(t)):
        options = []
        if isinstance(node, ast.If):
            options = [
                ("take_if", "test", ast.Constant(True)),
                ("skip_if", "test", ast.Constant(False)),
            ]
        elif isinstance(node, ast.Compare) and len(node.ops) == 1:
            ops = {
                ast.Lt: ast.LtE,
                ast.LtE: ast.Lt,
                ast.Gt: ast.GtE,
                ast.GtE: ast.Gt,
                ast.Eq: ast.NotEq,
                ast.NotEq: ast.Eq,
                ast.In: ast.NotIn,
                ast.NotIn: ast.In,
            }
            if type(node.ops[0]) in ops:
                options = [("comparison", "ops", [ops[type(node.ops[0])]()])]
        elif isinstance(node, ast.BoolOp):
            options = [("boolean", "op", ast.Or() if isinstance(node.op, ast.And) else ast.And())]
        elif isinstance(node, ast.BinOp):
            ops = {
                ast.Add: ast.Sub,
                ast.Sub: ast.Add,
                ast.Mult: ast.Add,
                ast.Div: ast.FloorDiv,
                ast.BitOr: ast.BitAnd,
                ast.BitAnd: ast.BitOr,
            }
            if type(node.op) in ops:
                options = [("arithmetic", "op", ops[type(node.op)]())]
        elif (
            isinstance(node, ast.Constant)
            and type(node.value) == int
            and -1000 <= node.value <= 1000
        ):
            options = [
                ("increment", "value", node.value + 1),
                ("decrement", "value", node.value - 1),
            ]
        elif isinstance(node, ast.Return) and node.value is not None:
            options = [("missing_return", "value", ast.Constant(None))]
        for label, attr, change in options:
            tree = copy.deepcopy(t)
            target = list(ast.walk(tree))[i]
            setattr(target, attr, change)
            candidate = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
            try:
                compile(candidate, "solution", "exec")
            except (SyntaxError, ValueError):
                continue
            yield (str(i) + "-" + label, candidate)


def check(source, tests, filename):
    # A fresh child isolates imports and state. No test output or reference code is returned.
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        rd, wr = os.pipe()
        pid = os.fork()
        if not pid:
            os.close(rd)
            with open("/dev/null", "w") as sink:
                os.dup2(sink.fileno(), 1)
                os.dup2(sink.fileno(), 2)
                result = {"status": "error"}
                try:
                    resource.setrlimit(resource.RLIMIT_AS, (320 * 1024**2, 320 * 1024**2))
                    signal.setitimer(signal.ITIMER_REAL, 1.4)
                    os.chdir(tmp)
                    sys.path.insert(0, tmp)
                    Path(filename).write_text(source)
                    for p in tests.glob("*.py"):
                        shutil.copy(p, p.name)
                    suite = unittest.defaultTestLoader.discover(".", pattern="*_test.py")
                    run = unittest.TestResult()
                    run.failfast = True
                    suite.run(run)
                    result = {
                        "status": "pass" if run.wasSuccessful() and run.testsRun else "fail",
                        "count": run.testsRun,
                    }
                    if run.failures or run.errors:
                        typ = "failure" if run.failures else "error"
                        test = (run.failures or run.errors)[0][0]
                        result[typ] = str(test.id()).split(".")[-1]
                except (OSError, MemoryError, ValueError, TypeError, RuntimeError, ImportError):
                    result = {"status": "error"}
                os.write(wr, json.dumps(result).encode())
                os._exit(0)
        os.close(wr)
        _, _status = os.waitpid(pid, 0)
        raw = os.read(rd, 3000)
        os.close(rd)
        return json.loads(raw) if raw else {"status": "aborted"}


def tests(task):
    name = task.name
    (file,) = (task / "environment/workspace").glob("*.py")
    src = (task / "tests/.meta/example.py").read_text()
    a = task / "tests"
    b = Path("/newer") / name
    ref = check(src, a, file.name)
    extra = check(src, b, file.name) if b.exists() else None
    out = {"baseline": ref, "newer_baseline": extra, "variants": {}}
    if ref["status"] == "pass":
        for ident, candidate in islice(edits(src), 100):
            result = check(candidate, a, file.name)
            row = {"original": result["status"]}
            if result["status"] == "pass" and extra and extra["status"] == "pass":
                row["newer"] = check(candidate, b, file.name)
            out["variants"][ident] = row
    return out


def certify(task, ident):
    # Recheck a difference through the official unmodified shell entry point.
    (file,) = (task / "environment/workspace").glob("*.py")
    src = (task / "tests/.meta/example.py").read_text()
    candidate = dict(islice(edits(src), 100))[ident]
    os.chdir("/app")
    Path(file.name).write_text(candidate)
    shutil.copytree(task / "tests", "/tests")
    run = subprocess.run(["bash", "/tests/test.sh"], capture_output=True, timeout=45, check=False)
    assert run.returncode == 0 and b"passed" in run.stdout
    return {
        "reward": int(Path("/logs/verifier/reward.txt").read_text()),
        "newer": check(candidate, Path("/newer") / task.name, file.name),
    }


def host():
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    for key in ("sample", "newer", "out"):
        p.add_argument(key, type=Path)
    p.add_argument("--certify", type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for task in sorted((args.sample / "aider_polyglot").resolve().iterdir()):

        def call(params, task=task):
            cmd = [
                "docker",
                "run",
                "--network",
                "none",
                "--memory",
                "620m",
                "--cpus",
                "0.85",
                "--pids-limit",
                "60",
                "--rm",
                "-v",
                f"{ROOT}:/probe:ro",
                "-v",
                f"{task}:/inputs/{task.name}:ro",
                "-v",
                f"{args.newer.resolve()}:/newer:ro",
                "reward-order:mutate",
                "python",
                "/probe/explore.py",
                "--inside",
                task.name,
                *params,
            ]
            return json.loads(subprocess.check_output(cmd, timeout=230))

        if not args.certify:
            row = call([])
            print(
                task.name,
                len(row["variants"]),
                sum(
                    "newer" in v and v["newer"]["status"] == "fail"
                    for v in row["variants"].values()
                ),
                flush=True,
            )
        else:
            raw = json.loads((args.certify / (task.name + ".json")).read_text())
            row = {
                key: call([key])
                for key, r in raw["variants"].items()
                if r.get("newer", {}).get("status") == "fail"
            }
            if not row:
                continue
            print(task.name, len(row), flush=True)
        (args.out / (task.name + ".json")).write_text(json.dumps(row, sort_keys=True) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "--inside":
        t = Path("/inputs") / sys.argv[2]
        print(json.dumps(tests(t) if len(sys.argv) == 3 else certify(t, sys.argv[3])))
    else:
        host()
