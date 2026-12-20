"""Fingerprint test logic, independent of names, imports and literal values."""

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

A = "aider_polyglot"
B = "bigcodebench_hard_complete"
BASE = Path(__file__).resolve().parent
SEED = "reward-order-grader-100-v1/"
DEPS = {"pandas", "matplotlib", "numpy", "sklearn", "seaborn", "scipy", "pytz"}
STANDARD = {
    "calendar",
    "collections",
    "contextlib",
    "copy",
    "csv",
    "datetime",
    "functools",
    "glob",
    "gzip",
    "io",
    "itertools",
    "json",
    "logging",
    "math",
    "os",
    "pathlib",
    "random",
    "re",
    "shutil",
    "statistics",
    "string",
    "tarfile",
    "tempfile",
    "time",
    "typing",
    "unicodedata",
    "unittest",
    "warnings",
    "zipfile",
    "sys",
    "importlib",
    "ast",
    "operator",
    "uuid",
    "decimal",
    "argparse",
    "filecmp",
    "textwrap",
    "fnmatch",
    "locale",
    "multiprocessing",
    "inspect",
    "threading",
    "base64",
    "hashlib",
    "pickle",
    "sqlite3",
    "xml",
    "bisect",
    "numbers",
    "difflib",
    "sysconfig",
    "email",
    "struct",
    "types",
    "urllib",
    "configparser",
    "queue",
    "timeit",
    "dataclasses",
    "array",
    "fractions",
}
EXCLUDE = re.compile(
    r"\b(virus|encrypt\w*|decrypt\w*|passwords?|attack|sequence|dna|crypt\w*|security|hash\w*|token|malware|login|credentials?|rsa|ports?|vulner\w*|protein|gene|commands?|microb\w*|prime|private key|hmac|cipher|urls?|network|authentication|secrets?|ssl|subprocess\w*|handler|processes|bat)\b",
    re.IGNORECASE,
)


def digest(x):
    return hashlib.sha256(x).hexdigest()


def files(d):
    return (
        [d / "tests/test_outputs.py"]
        if d.parent.name == B
        else list((d / "tests").glob("*_test.py"))
    )


def fingerprint(d):
    (file,) = files(d)
    t = ast.parse(file.read_text())
    # Ignore imports, helpers, solution signatures, shell boilerplate and existence checks.
    bodies = [
        ast.Module(body=n.body, type_ignores=[])
        for n in ast.walk(t)
        if isinstance(n, ast.FunctionDef)
        and n.name.startswith("test_")
        and n.name != "test_solution_exists"
    ]
    if not bodies:
        raise ValueError(file)
    for tree in bodies:
        for obj in ast.walk(tree):
            if isinstance(obj, ast.Constant):
                obj.value = None
            for attr in ("name", "id", "attr", "arg", "asname", "module"):
                if hasattr(obj, attr) and isinstance(getattr(obj, attr), str):
                    setattr(obj, attr, "_")
    return (
        digest(json.dumps(sorted(ast.dump(t) for t in bodies)).encode()),
        len(bodies),
        digest(file.read_bytes()),
    )


def eligible(d):
    if d.parent.name == A:
        return (
            d.name.startswith("polyglot_python_")
            and not "cipher" in d.name
            and (d / "tests/.meta/example.py").exists()
        )
    if EXCLUDE.search((d / "instruction.md").read_text()):
        return False
    t = ast.parse(files(d)[0].read_text())
    imports = {
        m.split(".")[0]
        for n in ast.walk(t)
        for m in (
            [n.module]
            if isinstance(n, ast.ImportFrom)
            else [v.name for v in n.names]
            if isinstance(n, ast.Import)
            else []
        )
        if m
    }
    return not imports - STANDARD - DEPS


def choose(root):
    result = {}
    seen = set()
    for family, want in [(A, 33), (B, 67)]:
        candidates = [d for d in (root / family).iterdir() if d.is_dir() and eligible(d)]
        print(family, len(candidates), "eligible", file=sys.stderr)
        n = 0
        for d in sorted(candidates, key=lambda d: digest((SEED + family + "/" + d.name).encode())):
            key, count, h = fingerprint(d)
            if key in seen:
                continue
            seen.add(key)
            result[family + "/" + d.name] = {"shape": key, "test_methods": count, "test_sha256": h}
            n += 1
            if n == want:
                break
        if n != want:
            raise ValueError((family, n))
    return result


if __name__ == "__main__":
    print(json.dumps(choose(Path(sys.argv[1])), indent=2, sort_keys=True))
