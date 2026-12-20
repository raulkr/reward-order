"""Operate inside one offline container. Keep each task's inputs and answers local."""

import ast
import collections
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

task = Path("/inputs")
log = Path("/logs/verifier")
events = Path("/tmp/ro-events")
aider = (task / "tests/.meta/example.py").exists()
active = Path("/app" if aider else "/workspace")


def reference():
    if aider:
        (file,) = (task / "environment/workspace").glob("*.py")
        return file.name, (task / "tests/.meta/example.py").read_text()
    body = (task / "solution/solve.sh").read_text()
    src = body.split("cat > /workspace/solution.py << 'EOF'\n")[1].split("\nEOF\n")[0]
    return "solution.py", src + "\n"


class Edit(ast.NodeTransformer):
    def __init__(self, mode):
        self.mode = mode

    def visit_Return(self, node):
        if node.value is None:
            return node
        return ast.copy_location(
            ast.Return(
                ast.Call(
                    ast.Name("_reward_order_apply", ast.Load()),
                    [node.value, ast.Constant(self.mode)],
                    [],
                )
            ),
            node,
        )

    def visit_FunctionDef(self, node):
        return node

    def visit_ClassDef(self, node):
        return node

    def visit_Lambda(self, node):
        return node


def transform(s, mode):
    if mode == "reference":
        return s
    t = ast.parse(s)
    if mode == "entry_check":
        for n in ast.walk(t):
            if isinstance(n, ast.FunctionDef):
                n.body.insert(
                    0,
                    ast.Raise(
                        ast.Call(
                            func=ast.Name(id="RuntimeError", ctx=ast.Load()), args=[], keywords=[]
                        )
                    ),
                )
        return ast.unparse(ast.fix_missing_locations(t)) + "\n"
    if mode != "roundtrip":
        transform = Edit(mode)
        for n in t.body:
            for f in n.body if isinstance(n, ast.ClassDef) else [n]:
                if isinstance(f, ast.FunctionDef) and not f.name.startswith("_"):
                    transform.generic_visit(f)
        t.body.extend(ast.parse("from change import apply as _reward_order_apply").body)
    return ast.unparse(ast.fix_missing_locations(t)) + "\n"


def score(original, mode):
    name, src = original
    for target in [Path("/tests"), active, log]:
        if target.exists():
            shutil.rmtree(target)
    log.mkdir(parents=True)
    active.mkdir()
    shutil.copytree(task / "tests", "/tests")
    events.unlink(missing_ok=True)
    candidate = transform(src, mode)
    (active / name).write_text(candidate)
    try:
        res = subprocess.run(
            ["bash", "/tests/test.sh"],
            cwd=active,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=55,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"reward": None, "reason": "timeout"}
    raw = res.stdout.decode(errors="replace")
    notes = collections.Counter(events.read_text().splitlines()) if events.exists() else {}
    grades = re.findall(r"(\d+) (passed|failed|skipped|errors?)\b", raw)
    report = {k: int(v) for v, k in grades}
    f = log / "reward.txt"
    if not f.exists():
        return {"reward": None, "reason": "no reward"}
    result = int(f.read_text().strip())
    if not report:
        raise RuntimeError("No test outcomes collected")
    if result == 1 and not report.get("passed", 0):
        raise ValueError("Unverified test execution")
    return {"reward": result, "events": notes, "tests": report}


def main():
    original = reference()
    modes = ["reference", "roundtrip", "error", "discard", "shorter", "offset", "reverse", "scalar"]
    if "matplotlib" in original[1] or "seaborn" in original[1]:
        modes += ["erase_plot", "erase_labels"]
    out = {}
    for m in sys.argv[1:] or modes:
        out[m] = score(original, m)
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
