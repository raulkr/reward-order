"""Build an ordered pool without consulting mutant scores."""

import ast
import hashlib
import json
from pathlib import Path
import re
import sys


def digest(b):
    return hashlib.sha256(b).hexdigest()


def shape(src):
    # Preserve operators and structure. Discard comments, strings and names.
    tree = ast.parse(src)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)):
            if ast.get_docstring(n) is not None:
                del n.body[0]
        if isinstance(n, ast.Constant):
            n.value = type(n.value).__name__
        for attr in ("id", "name", "attr", "arg", "asname"):
            if isinstance(getattr(n, attr, None), str):
                setattr(n, attr, "_")
    return digest(ast.dump(tree).encode())


def choose(root, hub):
    seen = set()
    pool = []
    for p in sorted(root.glob("*")):
        if not p.is_dir():
            continue
        df = (p / "environment/Dockerfile").read_text()
        if re.search(r"^(?:COPY|RUN|ADD)", df, re.M):
            continue
        m = json.loads((hub / (p.name + ".json")).read_text())
        hashes = {f["path"]: f["content_hash"] for f in m["files"]}
        for name, sha in hashes.items():
            assert digest((p / name).read_bytes()) == sha, (p, name)
        sql = (p / "solution/solve.sh").read_text()
        tests = (p / "tests/test_outputs.py").read_text()
        spec = (p / "instruction.md").read_text()
        names = list(
            dict.fromkeys(
                re.findall(r"^\s*cat [^\n]*?/([a-zA-Z_0-9]+)\.sql", sql, re.M)
            )
        )
        models = [
            name
            for name in names
            if name in tests and name in spec and name != "generate_schema_name"
        ]
        if not models:
            continue
        grain = bool(
            re.search(
                r"one (?:row|record|entry)|\bunique\b|no dupl|single row", spec, re.I
            )
        )

        def rank(name):
            return (
                name.startswith(("int_", "stg_")),
                -len(re.findall(r"\b" + name + r"\b", tests)),
                models.index(name),
            )

        fingerprint = shape(tests)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        pool.append(
            dict(
                id=p.name,
                shape=fingerprint,
                task_sha256=m["content_hash"],
                hashes=hashes,
                explicit=grain,
                rows="_rows" in tests,
                models=sorted(models, key=rank),
            )
        )
    return sorted(pool, key=lambda r: (not r["explicit"], not r["rows"], r["id"]))


if __name__ == "__main__":
    print(json.dumps(choose(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
