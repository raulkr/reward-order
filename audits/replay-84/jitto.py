"""Reconstruct DuckDB project files from public Jitto Build ATIF tool calls.

Supported here: quoted EOF writes, Write/Edit and a locked set of file edits.
Never run trajectory commands on the host. Omit exploratory queries, package
installs, logs, generated dbt output, and files for the unused Snowflake backend.
The grade step independently materializes the recovered project offline.
"""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath
from uuid import UUID

IMAGE = "ghcr.io/snowflake-labs/data-eng-bench-base@sha256:44ba3dcf5690da2752aa8c0874ffe4c73b124ca0b61b8979b93fe2eb4643b5ca"
DBT_ROOT = "/app/dbt_models_duckdb"
HERE = Path(__file__).resolve().parent
NAME = re.compile(
    r"/app/(?:dbt_project|dbt_models_duckdb)/(?:[\w.-]+/)*[\w.-]+\.(?:sql|yml|yaml)"
)
CWD = re.compile(r"(?:^|[;&]\s*)cd\s+([/\w.-]+)(?=$|\s|;)")
HEREDOC = re.compile(r"^(.*)<<'EOF'\s*$")
CAT = re.compile(r"(?:^|[;&]\s*|do )cat\s*(>>?)\s*(\S+)\s*$")
SED = re.compile(r"""(?:^|[;&]\s*|do )(sed -i (?:'[^']*'|"(?:\\.|[^"])*") [^;&]+)""")
MOVE = re.compile(r"(?:^|[;&]\s*)(mv [\w/.-]+ [\w/.-]+)")


def path_at(cwd, path):
    return os.path.normpath(str(PurePosixPath(cwd) / path))


def valid(path):
    return NAME.fullmatch(path) and ".." not in PurePosixPath(path).parts


def calls(archive):
    with tarfile.open(archive, "r:gz") as tar:
        member = tar.getmember("agent/trajectory.json")
        if not member.isfile() or member.size > 32_000_000:
            raise ValueError("invalid trajectory")
        trace = json.load(tar.extractfile(member))
    for step in trace["steps"]:
        yield from step.get("tool_calls", [])


def plan(archive):
    """Interpret path changes and record only operations on DuckDB project files."""
    cwd = "/app"
    ops = []
    for call in calls(archive):
        name = call["function_name"]
        args = call["arguments"]
        if name == "TaskStop":
            continue
        if name in ("Write", "Edit"):
            if valid(args["file_path"]):
                ops.append([name, args["file_path"], args])
            continue
        if name != "Bash":
            raise ValueError(name)
        lines = iter(args["command"].split("\n"))
        for line in lines:
            doc = HEREDOC.match(line)
            if doc:
                body = []
                for inner in lines:
                    if inner == "EOF":
                        break
                    body.append(inner)
                else:
                    raise ValueError("unterminated heredoc")
                body = "\n".join(body) + "\n"
                line = doc[1]
            events = [
                (m.start(), kind, m[1])
                for kind, pattern in (("cd", CWD), ("mv", MOVE), ("sed", SED))
                for m in pattern.finditer(line)
            ]
            for _, kind, arg in sorted(events):
                if kind == "cd":
                    cwd = path_at(cwd, arg)
                elif kind == "mv":
                    ops.append([kind, cwd, arg])
                else:
                    sed = arg.strip().replace("dbt_models_$p/", "dbt_models_duckdb/")
                    if (
                        "dbt_models_snowflake" in sed
                        or "dbt_models_snowflake" in cwd
                        or sed.endswith("/dev/null")
                    ):
                        continue
                    if sed.endswith(" $f"):
                        paths = re.search(r"for f in ([\w/ .-]+); do sed -i", line)[1]
                        sed = sed[:-2] + paths
                    ops.append(["sed", cwd, sed])
            if not doc:
                continue
            cat = CAT.search(line)
            if cat:
                dest = path_at(cwd, cat[2].replace("$d/", "/app/dbt_models_duckdb/"))
                if valid(dest):
                    ops.append(["append" if cat[1] == ">>" else "write", dest, body])
                elif not dest.startswith(
                    ("/tmp/", "/etc/", "/app/dbt_models_snowflake/")
                ):
                    raise ValueError(f"unexpected destination {dest}")
            elif "python3" in line and ".write(" in body:
                if not cwd.startswith("/app/dbt_models_snowflake"):
                    ops.append(["python", cwd, body])
            elif "python3" not in line:
                raise ValueError("unrecognized heredoc")
    if not ops:
        raise ValueError("no files")
    return ops


def direct(ops):
    files = {}
    for kind, path, body in ops:
        if kind == "Write":
            files[path] = body["content"]
        elif kind == "Edit":
            old = body["old_string"]
            if files[path].count(old) != 1:
                raise ValueError("non-unique edit")
            files[path] = files[path].replace(old, body["new_string"])
        elif kind == "write":
            files[path] = body
        elif kind == "append":
            files[path] = files.get(path, "") + body
        else:
            raise ValueError("requires sandbox")
    return files


def dump(files, out):
    if not files or any(not valid(k) for k in files):
        raise ValueError("unexpected overlay")
    out.mkdir(parents=True, exist_ok=False)
    for path, text in files.items():
        target = out / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode())


# Isolate the small, reviewed edit programs from all credentials, network, and
# host files. An empty /app volume has no original source or answer key.
INSIDE = r"""
import glob, json, os, shlex, subprocess, sys
from pathlib import Path
for kind, path, data in json.load(sys.stdin):
    file = Path(path)
    if kind in ('Write', 'write', 'append'):
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open('a' if kind == 'append' else 'w') as f:
            f.write(data['content'] if kind == 'Write' else data)
    elif kind == 'Edit':
        text = file.read_text()
        assert text.count(data['old_string']) == 1
        file.write_text(text.replace(data['old_string'], data['new_string']))
    elif kind in ('sed', 'mv'):
        parts = shlex.split(data)
        assert parts[0] == kind
        args = []
        for v in parts:
            if v == "models/*.sql":
                args.extend(sorted(glob.glob(v, root_dir=path)))
            else:
                args.append(v)
        subprocess.run(args, cwd=path, check=True)
    elif kind == 'python':
        # The sole sys.argv use in the locked plans loops over both backends.
        subprocess.run([sys.executable, '-I', '-c', data, 'dbt_models_duckdb'],
                       cwd=path, check=True, stdout=sys.stderr)
    else:
        raise ValueError(kind)
print(json.dumps({str(f): f.read_text() for f in Path('/app').rglob('*') if f.is_file()}))
"""


def sandbox(ops):
    cmd = [
        "docker",
        "run",
        "-i",
        "--rm",
        "--pull",
        "never",
        "--network",
        "none",
        "--pids-limit",
        "24",
        "--cpus",
        "1",
        "--memory",
        "256m",
        "--security-opt",
        "no-new-privileges",
        "--cap-drop",
        "ALL",
        "--read-only",
        "--tmpfs",
        "/app:rw,noexec,nosuid,size=8m",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=8m",
        "--entrypoint",
        "python",
        IMAGE,
        "-I",
        "-c",
        INSIDE,
    ]
    # A recorded edit/undo pair reads the baked-in project configuration.
    initial = {}
    if any(
        k == "python" and d == DBT_ROOT and "dbt_project.yml" in body
        for k, d, body in ops
    ):
        filename = DBT_ROOT + "/dbt_project.yml"
        value = subprocess.check_output(
            [
                "docker",
                "run",
                "--rm",
                "--pull",
                "never",
                "--network",
                "none",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--read-only",
                "--memory",
                "128m",
                "--pids-limit",
                "16",
                "--entrypoint",
                "cat",
                IMAGE,
                filename,
            ],
            text=True,
            timeout=30,
        )
        initial[filename] = value
        ops = [["write", filename, value], *ops]
    result = subprocess.run(
        cmd,
        input=json.dumps(ops),
        text=True,
        stdout=subprocess.PIPE,
        check=True,
        timeout=45,
    )
    return {k: v for k, v in json.loads(result.stdout).items() if initial.get(k) != v}


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


PIN = "788eeb58f69dd7bb204fd3edfd4e274e8dbdee98a992c275aa8706c3450df374"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "base", type=Path, help="Private folder with raw/<trial>/archive"
    )
    args = parser.parse_args()
    base = args.base
    os.umask(0o077)
    trials = [
        row["trial"]
        for row in json.loads((HERE / "roster.json").read_text())
        if row["agent"] == "jitto-build"
    ]
    if (
        len(trials) != 42
        or len(set(trials)) != 42
        or any(str(UUID(t)) != t for t in trials)
    ):
        raise ValueError("unexpected trial set")
    pins = {
        row["trial"]: row["archive_sha256"]
        for row in json.loads((HERE / "archives.json").read_text())
    }
    plans = {}
    for t in trials:
        archive = base / "raw" / t / "archive"
        if (
            archive.stat().st_size > 128 << 20
            or hashlib.sha256(archive.read_bytes()).hexdigest() != pins[t]
        ):
            raise ValueError("Unexpected trial archive " + t)
        plans[t] = plan(archive)
    if fingerprint(plans) != PIN:
        raise ValueError("Plan digest mismatch. Refusing to run unreviewed file edits.")
    out = base / "jittodev"
    out.mkdir(exist_ok=True)

    def materialize(t):
        ops = plans[t]
        dynamic = any(k in ("python", "sed", "mv") for k, _, _ in ops)
        files = sandbox(ops) if dynamic else direct(ops)
        dest = base / "overlays" / t
        if dest.exists():
            old = {
                "/" + str(p.relative_to(dest)): p.read_text()
                for p in dest.rglob("*")
                if p.is_file()
            }
            if files != old:
                raise ValueError("Existing overlay differs for " + t)
        else:
            dump(files, dest)
        result = {
            "trial": t,
            "operations": len(ops),
            "files": len(files),
            "method": "isolated_edits" if dynamic else "literal_writes",
            "plan_sha256": fingerprint(ops),
            "contents_sha256": fingerprint(files),
        }
        print(t, result["method"], len(files), flush=True)
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        reports = list(pool.map(materialize, trials))
    (out / "diagnostics.json").write_text(json.dumps(reports, indent=2) + "\n")


if __name__ == "__main__":
    main()
