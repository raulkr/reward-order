"""Reconstruct data-agent project files from observed successful ATIF file calls.

Use a private workspace containing raw/<trial>/archive.
No commands from a trajectory run here. The only container command reads a
known configuration file from the same image as the replay. Files are private.
"""

import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMAGE = "ghcr.io/snowflake-labs/data-eng-bench-base@sha256:44ba3dcf5690da2752aa8c0874ffe4c73b124ca0b61b8979b93fe2eb4643b5ca"
BASE = "/app/dbt_models_duckdb/dbt_project.yml"
BASE_DIGEST = "063f42e5fd3a8e73c9925e9b76bb1c1d7657f096dd6bb52d270f809f560acb78"
PATH = re.compile(
    r"/app/(?:dbt_project|dbt_models_duckdb|dbt_models_snowflake)/(?:[\w.-]+/)*[\w.-]+\.(?:sql|yml|md)"
)
READERS = {
    "Glob",
    "Grep",
    "mcp__data__describe_table",
    "mcp__data__query_database",
    "mcp__data__list_tables",
    "mcp__data__hydrate",
}


def initial_config():
    data = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            "--pids-limit",
            "100",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            "400m",
            "--cpus",
            "1",
            "--entrypoint",
            "cat",
            IMAGE,
            BASE,
        ],
        timeout=60,
    )
    if hashlib.sha256(data).hexdigest() != BASE_DIGEST:
        raise ValueError("initial project config digest mismatch")
    return data.decode()


def calls(archive):
    with tarfile.open(archive) as stream:
        info = stream.getmember("agent/trajectory.json")
        if not info.isfile() or info.size > 32 * 1024 * 1024:
            raise ValueError("unexpected trajectory member")
        doc = json.load(stream.extractfile(info))
    for step in doc["steps"]:
        for call in step.get("tool_calls") or []:
            response = [
                a["content"]
                for a in step["observation"]["results"]
                if a["source_call_id"] == call["tool_call_id"]
            ]
            if len(response) != 1:
                raise ValueError("cannot attribute tool result")
            yield call["function_name"], call["arguments"], response[0]


def reconstruct(archive):
    state = {}
    seen = collections.Counter()
    checked = set()
    for op, params, response in calls(archive):
        if op == "Read":
            # Cross-check only evidence after a recovered write to this file.
            path = params["file_path"]
            if path in state and not response.startswith("<tool_use_error>"):
                contents = state[path].split("\n")
                seen["readbacks"] += 1
                checked.add(path)
                for line in response.split("\n"):
                    n, sep, text = line.partition("\t")
                    if not sep or not n.isdigit() or not 1 <= int(n) <= len(contents):
                        raise ValueError("unrecognized read-back")
                    if contents[int(n) - 1] != text:
                        raise ValueError("read-back mismatch")
                    seen["lines_checked"] += 1
            continue
        if op in READERS:
            continue
        if op == "Bash":
            # No shell execution. This cohort only built projects, inspected data,
            # or was blocked by the agent's policy before attempting other calls.
            cmd = params["command"]
            if response.startswith("PreToolUse:Bash hook error"):
                seen["blocked"] += 1
            elif cmd in ("echo $DB_TYPE", "printenv DB_TYPE"):
                if response.strip() != "duckdb":
                    raise ValueError("expected DuckDB backend")
                seen["duckdb"] += 1
            elif "dbt-workflow/" in cmd and (
                "scan_project.py" in cmd or "validate_project.py" in cmd
            ):
                seen["inspection"] += 1
            elif re.search(
                r"\bdbt (run|build|test|compile|debug|parse|deps|ls)\b", cmd
            ):
                seen["dbt"] += 1
            else:
                raise ValueError("unclassified shell call")
            continue
        if op not in ("Write", "Edit"):
            raise ValueError("unknown tool")
        path = params["file_path"]
        if (
            not PATH.fullmatch(path)
            or ".." in path.split("/")
            or "." in path.split("/")
        ):
            raise ValueError("outside project or unsupported file type")
        if response.startswith("<tool_use_error>"):
            seen["failed_edit"] += 1
            continue
        if op == "Write":
            if not response.startswith(
                (
                    f"File created successfully at: {path} ",
                    f"The file {path} has been updated successfully.",
                )
            ):
                raise ValueError("unknown write outcome")
            state[path] = params["content"]
            seen["write"] += 1
            continue
        if not response.startswith(
            (
                f"The file {path} has been updated successfully.",
                f"The file {path} has been updated. All occurrences were successfully replaced.",
            )
        ):
            raise ValueError("unknown edit outcome")
        if path not in state and path == BASE:
            state[path] = initial_config()
            seen["base_config"] += 1
        if path not in state:
            raise ValueError("no initial file")
        before = params["old_string"]
        count = state[path].count(before)
        multi = params.get("replace_all", False)
        if not before or count == 0 or (count != 1 and not multi):
            raise ValueError("literal replacement not reproducible")
        state[path] = state[path].replace(
            before, params["new_string"], -1 if multi else 1
        )
        seen["edit"] += 1
    if not seen["duckdb"] or not any(path.endswith(".sql") for path in state):
        raise ValueError("missing backend or authored SQL")
    seen["files_checked"] = len(checked)
    return state, dict(seen)


def save(overlay, files):
    digests = {
        name: hashlib.sha256(data.encode()).hexdigest() for name, data in files.items()
    }
    if overlay.exists():
        existing = {
            "/" + p.relative_to(overlay).as_posix(): hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
            for p in overlay.rglob("*")
            if p.is_file()
        }
        if existing != digests:
            raise ValueError("different overlay exists")
    else:
        overlay.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=overlay.parent) as tmp:
            root = Path(tmp) / "work"
            for path, data in files.items():
                dest = root / path[1:]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data.encode())
            root.rename(overlay)
    pairs = sorted((path[1:], digest) for path, digest in digests.items())
    return hashlib.sha256(json.dumps(pairs, separators=(",", ":")).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    root = args.workspace
    os.umask(0o077)
    pins = {
        item["trial"]: item["archive_sha256"]
        for item in json.loads((HERE / "archives.json").read_text())
    }
    reports = {}
    for row in json.loads((HERE / "roster.json").read_text()):
        if row["agent"] != "data-agent":
            continue
        key = str(uuid.UUID(row["trial"]))
        if key in reports:
            raise ValueError("duplicate trial")
        try:
            archive = root / "raw" / key / "archive"
            if (
                archive.stat().st_size > 128 << 20
                or hashlib.sha256(archive.read_bytes()).hexdigest() != pins[key]
            ):
                raise ValueError("archive does not match the published study")
            files, stats = reconstruct(archive)
            sha = save(root / "overlays" / key, files)
            reports[key] = {
                "status": "ok",
                "files": len(files),
                "digest": sha,
                "counts": stats,
            }
        except (
            ValueError,
            OSError,
            KeyError,
            tarfile.TarError,
            subprocess.SubprocessError,
        ) as exc:
            reports[key] = {"status": "incomplete", "reason": str(exc)}
            print(key, type(exc).__name__, str(exc))
    dest = root / "deepdev" / "diagnostics.json"
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest.write_text(json.dumps(reports, indent=2, sort_keys=True) + "\n")
    done = sum(r["status"] == "ok" for r in reports.values())
    print(f"Reconstructed {done}/{len(reports)} data-agent overlays")
    if done != len(reports):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
