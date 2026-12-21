"""Run in the isolated benchmark base. No grading code is rewritten."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import duckdb

ROOT = Path("/app/dbt_models_duckdb")
TASK = Path("/task")
OUT = Path("/logs/verifier/reward.txt")
DB = os.environ["DUCKDB_PATH"]
os.environ.update(
    DBT_SEND_ANONYMOUS_USAGE_STATS="false",
    OPENBLAS_NUM_THREADS="1",
    RAYON_NUM_THREADS="2",
    OMP_NUM_THREADS="1",
)


def run(*args, cwd="/app"):
    p = subprocess.run(
        args,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        errors="replace",
        text=True,
        timeout=480,
    )
    print(p.stdout[-5000:] if p.returncode else p.stdout[-650:], flush=True)
    return p


def grade():
    OUT.unlink(missing_ok=True)
    p = run("bash", "/tests/test.sh")
    r = float(OUT.read_text()) if OUT.is_file() else None
    counts = {
        k: int((re.findall(r"(\d+) " + k + r"\b", p.stdout) or ["0"])[-1])
        for k in ("passed", "failed", "skipped", "errors")
    }
    return dict(reward=r, exit=p.returncode, **counts)


def log(result):
    print("OBSERVATION " + json.dumps(result, sort_keys=True), flush=True)


def dimension(db, model):
    """Find a real populated output and prefer unique identifiers over categories."""
    relations = db.execute(
        "select table_schema from information_schema.tables where lower(table_name)=? order by table_schema != 'main', table_schema",
        [model.lower()],
    ).fetchall()
    if len(relations) > 1:
        # A base-image table can share a name with the submitted model.
        # Prefer an explicit schema in the verifier over the default database.
        code = Path("/tests/test_outputs.py").read_text()
        matches = re.findall(
            r"""^\s*(?:MODEL_)?SCHEMA\s*=\s*['"](\w+)['"]""", code, re.M
        )
        preferred = {value.lower() for value in matches}
        if len(preferred) == 1:
            relations.sort(key=lambda row: row[0].lower() not in preferred)
    for (schema,) in relations:
        if not re.fullmatch(r"\w+", schema):
            continue
        target = f'"{schema}"."{model}"'
        cols = [
            (name, typ)
            for name, typ, *_ in db.execute("describe " + target).fetchall()
            if re.fullmatch(r"[a-zA-Z_]\w*", name)
        ]
        potential = [
            name
            for name, typ in cols
            if typ in ("VARCHAR", "DATE", "TIMESTAMP")
            or re.search(
                r"(_id|_key|_date|_month|_code|_year|_week|_sk|_number|^id)$",
                name,
                re.I,
            )
        ]
        potential = sorted(
            potential,
            key=lambda name: not bool(re.search(r"(_id|_key|^id)$", name, re.I)),
        )
        counts = db.execute(
            "SELECT count(*)"
            + "".join(f', count(distinct "{c}")' for c in potential[:8])
            + " FROM "
            + target
        ).fetchone()
        n = counts[0]
        if n == 0:
            return target, 0, None
        for name, k in zip(potential, counts[1:]):
            if n == k and n > 1:
                return target, n, name
        return target, n, None


def sql_edit(s, key, kind):
    # Wrap the original SELECT. Leave dbt config and refs in place.
    q = s.strip().rstrip(";")
    cte = "with audit_rows as (\n" + q + "\n)\n"
    if kind == "omit":
        return cte + f'select * exclude ("{key}") from audit_rows\n'
    if kind == "double":
        return (
            cte
            + "select * from audit_rows union all (select * from audit_rows limit 1)\n"
        )
    if kind == "empty":
        return cte + "select * from audit_rows where false\n"
    k = '"' + key + '"'
    value = f"min({k}) over ()"
    if kind == "pair":
        value = f"case when {k} = max({k}) over () then {value} else {k} end"
    return cte + f"select * replace ({value} as {k}) from audit_rows\n"


def observe(target, key):
    cols = "count(*)" + (f', count(distinct "{key}")' if key else "")
    with duckdb.connect(DB, read_only=True) as conn:
        r = conn.execute(f"SELECT {cols} FROM {target}").fetchone()
    return {"rows": r[0], "distinct": r[1] if key else None}


def main():
    names = json.loads(sys.argv[1])
    requested = sys.argv[2]
    # This image includes dbt_utils, so dependency resolution can stay offline.
    assert (ROOT / "dbt_packages/dbt_utils").is_dir()
    bins = Path("/tmp/offline")
    bins.mkdir(exist_ok=True)
    launcher = bins / "dbt"
    launcher.write_text(
        '#!/bin/sh\nif [ "$1" = deps ]; then exit 0; fi\nexec '
        + shutil.which("dbt")
        + ' "$@"\n'
    )
    launcher.chmod(0o755)
    if not shutil.which("duckdb"):
        # Some solve scripts use the CLI for cleanup. The published image has the
        # Python package only. Execute their SQL unchanged against the same file.
        cli = bins / "duckdb"
        cli.write_text('#!/bin/sh\nexec python /duckdb-cli.py "$@"\n')
        cli.chmod(0o755)
    os.environ["PATH"] = str(bins) + ":" + os.environ["PATH"]
    shutil.copytree(TASK / "tests", "/tests", dirs_exist_ok=True)
    if Path("/patch.py").is_file():
        shutil.copyfile("/patch.py", "/tests/test_outputs.py")
    initial = {
        "tests": hashlib.sha256(Path("/tests/test_outputs.py").read_bytes()).hexdigest()
    }
    p = run("bash", "/task/solution/solve.sh")
    initial["solve"] = p.returncode
    if p.returncode:
        log(initial)
        return
    # Prefer a project created by solve.sh when its models match our candidates.
    project = ROOT
    for config in sorted(Path("/app").glob("*/dbt_project.yml")):
        if (
            config.parent.name in ("dbt_models_duckdb", "dbt_models_snowflake")
            or config.parent.is_symlink()
        ):
            continue
        if any(sql.stem in names for sql in (config.parent / "models").rglob("*.sql")):
            project = config.parent
            break
    # The optional project override is needed for standalone projects when
    # the grader would otherwise build the image's entire sample warehouse.
    if (
        "--use-solution-project" in sys.argv[3:]
        and project != ROOT
        and "DBT_PROJECT_DIR_DUCKDB" in Path("/tests/test_outputs.py").read_text()
        and str(project) in (TASK / "instruction.md").read_text()
    ):
        os.environ["DBT_PROJECT_DIR_DUCKDB"] = str(project)
        initial["project_override"] = str(project)
    initial["reference"] = grade()
    log(initial)
    if initial["reference"]["reward"] != 1:
        return

    def columns(target):
        with duckdb.connect(DB, read_only=True) as con:
            return [row[0] for row in con.execute("describe " + target).fetchall()]

    fallback = None
    with duckdb.connect(DB, read_only=True) as db:
        for name in names:
            candidates = list((project / "models").rglob(name + ".sql"))
            if len(candidates) != 1:
                continue
            info = dimension(db, name)
            if info and info[1]:
                break
            if info and not fallback:
                fallback = (name, candidates, info)
        else:
            if not fallback:
                return
            name, candidates, info = fallback
    path = candidates[0]
    target, n, key = info
    orig = path.read_text()
    initial.update(
        model=name,
        key=key,
        before=observe(target, key),
        sql_sha256=hashlib.sha256(orig.encode()).hexdigest(),
    )
    if n == 0:
        cols = columns(target)
        if len(cols) < 2:
            return
        initial["omitted"] = next(c for c in cols if re.fullmatch("[A-Za-z_]\\w*", c))
        initial["before"]["columns"] = len(cols)
        if requested == "auto":
            requested = "omit"
    log(initial)
    for index, kind in enumerate(requested.split(",")):
        if kind == "auto":
            kind = "collapse" if key else "double"
        if kind in ("pair", "collapse") and not key:
            continue
        path.write_text(sql_edit(orig, initial.get("omitted") or key, kind))
        item = initial[kind] = {}
        # Rebuild explicitly if tests just read existing models.
        test = (Path("/tests/test_outputs.py")).read_text()
        # A late idempotency test can be the only dbt invocation. In that
        # case the changed table must exist before earlier tests inspect it.
        late = re.search(
            r"^class \w*idempoten\w*", test.partition("dbt run")[0], re.I | re.M
        )
        if "dbt run" not in test or index or late:
            item["build"] = run("dbt", "run", "--select", name, cwd=project).returncode
            if item["build"]:
                log(initial)
                continue
        item.update(grade())
        item["after"] = observe(target, key)
        if item["after"] == initial["before"] and "build" not in item:
            item["build"] = run("dbt", "run", "--select", name, cwd=project).returncode
            if item["build"] == 0:
                item.update(grade())
                item["after"] = observe(target, key)
        item["applied"] = item.get("build", 0) == 0 and item["after"]["rows"] == {
            "double": n + 1,
            "empty": 0,
        }.get(kind, n)
        if kind == "omit":
            remaining = columns(target)
            item["after"]["columns"] = len(remaining)
            item["applied"] &= (
                len(remaining) == len(cols) - 1 and initial["omitted"] not in remaining
            )
        if kind in ("pair", "collapse"):
            item["applied"] &= item["after"]["distinct"] == (
                1 if kind == "collapse" else n - 1
            )
        log(initial)
        path.write_text(orig)


if __name__ == "__main__":
    main()
