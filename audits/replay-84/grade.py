"""Score a recovered project twice in fresh, isolated Docker containers.

Arguments: TASK_DIR PATCHED_TEST_OUTPUTS_PY OVERLAY_DIR PRIVATE_OUTPUT_DIR
Optional: --archive path/to/original/trial.tar.gz for per-test reconciliation.
The output directory contains PRIVATE logs and the structured summary.json.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import time
import uuid

IMAGE = "ghcr.io/snowflake-labs/data-eng-bench-base@sha256:44ba3dcf5690da2752aa8c0874ffe4c73b124ca0b61b8979b93fe2eb4643b5ca"
NODE = re.compile(
    r"^\S*test_outputs\.py::(.+?)[ \t]+(PASSED|FAILED|SKIPPED|ERROR)"
    r"(?:[ \t]+\[.*\])?[ \t]*$", re.M,
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inventory(overlay):
    if not (overlay / "app").is_dir():
        raise ValueError("Expected an app/ directory in the recovered project")
    files = []
    for path in sorted(overlay.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError("Expected only regular files and directories")
        if path.is_file():
            rel = path.relative_to(overlay).as_posix()
            if rel.startswith("app/") or rel == "root/.dbt/profiles.yml":
                files.append((rel, sha(path.read_bytes())))
    if not files:
        raise ValueError("The replay overlay is empty")
    return sha(json.dumps(files, separators=(",", ":")).encode())


def brief(node):
    # Never transfer a parametrized value or an assertion message to the summary.
    base = node.partition("[")[0]
    return base if re.fullmatch(r"[\w:]+", base, re.ASCII) else "unknown"


def parse(text, result):
    nodes = NODE.findall(text)
    vector = dict(nodes)
    collected = re.findall(r"collected (\d+) items?\b", text)
    count = int(collected[0]) if collected else 0
    result.update(
        collected=count,
        status_sha256=sha(json.dumps(sorted(nodes), separators=(",", ":")).encode()),
        failed_ids=[brief(n) for n, status in nodes if status == "FAILED"],
        error_ids=[brief(n) for n, status in nodes if status == "ERROR"],
    )
    for key, status in [("passed", "PASSED"), ("failed", "FAILED"),
                        ("errors", "ERROR"), ("skipped", "SKIPPED")]:
        result[key] = sum(s == status for _, s in nodes)
    if "state" not in result:
        if result.get("build_exit") not in (0, None):
            result["state"] = "build_error"
        elif result.get("reward") not in (0, 1):
            result["state"] = "no_reward"
        elif not count or count != len(nodes) or len(vector) != count:
            result["state"] = "incomplete_tests"
        elif result["errors"]:
            result["state"] = "test_error"
        elif result.get("exit", 1 - result["reward"]) != 1 - result["reward"]:
            result["state"] = "inconsistent_exit"
        else:
            result["state"] = "scored"
    return result, vector


def archived(path):
    with tarfile.open(path, "r:gz") as archive:
        def read(name):
            item = archive.getmember(f"verifier/{name}")
            if not item.isfile() or item.size > 16 * 1024**2:
                raise ValueError("Unexpected archived log member")
            return archive.extractfile(item).read().decode(errors="replace")
        return parse(read("test-stdout.txt"), {"reward": int(read("reward.txt"))})


def run(args, label):
    name = "replay84-" + uuid.uuid4().hex
    tests = args.task / "tests"
    source = tests / "test_outputs.py" if label == "original" else args.patch
    mounts = {
        Path(__file__).with_name("inside.py"): "/inside.py",
        tests / "test.sh": "/tests/test.sh",
        source: "/tests/test_outputs.py",
        args.overlay: "/overlay",
    }
    command = [
        "docker", "run", "--rm", "--pull", "never", "--name", name,
        "--network", "none", "--cap-drop", "ALL", "--pids-limit", "240",
        "--security-opt", "no-new-privileges", "--memory", "2300m",
        "--cpus", "2", "--entrypoint", "python",
    ]
    for path, inside in mounts.items():
        if not path.exists() or ":" in str(path.resolve()):
            raise ValueError(f"Invalid mount path for {inside}")
        command.extend(["-v", f"{path.resolve()}:{inside}:ro"])
    command.extend([IMAGE, "-I", "-u", "/inside.py", args.task.name])
    result = {"reward": None, "build_exit": None, "exit": None,
              "tests_sha256": sha(source.read_bytes())}
    start = time.monotonic()
    log = args.out / (label + ".log")
    with log.open("wb") as stream:
        try:
            p = subprocess.run(command, timeout=args.timeout, stdout=stream,
                               stderr=subprocess.STDOUT)
            result["container_exit"] = p.returncode
            if p.returncode:
                result["state"] = "container_error"
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
            result["state"] = "timeout"
    result["seconds"] = round(time.monotonic() - start, 2)
    text = log.read_text(errors="replace")
    body, end, summary = text.rpartition("\nGRADE ")
    if end and "state" not in result:
        result.update(json.loads(summary))
        text = body
    return parse(text, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("task", "patch", "overlay", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--only", choices=("original", "patched"))
    parser.add_argument("--timeout", type=int, default=480)
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir(parents=True, exist_ok=False)
    results = {"task": args.task.name, "overlay_sha256": inventory(args.overlay)}
    sets = {}
    if args.archive:
        results["archived"], sets["archived"] = archived(args.archive)
    for label in ("original", "patched"):
        if not args.only or args.only == label:
            results[label], sets[label] = run(args, label)
    if results["overlay_sha256"] != inventory(args.overlay):
        raise ValueError("Overlay changed during replay")
    if "archived" in sets and "original" in sets:
        results["matches_archived_tests"] = (
            results["archived"]["collected"] > 0
            and results["archived"]["collected"] == results["original"]["collected"]
            and results["archived"]["collected"] == len(sets["original"])
            and results["archived"]["status_sha256"] == results["original"]["status_sha256"]
        )
    if "original" in sets and "patched" in sets:
        a, b = sets["original"], sets["patched"]
        results["added_tests"] = len(b.keys() - a.keys())
        results["removed_tests"] = len(a.keys() - b.keys())
        for key, outcome in (("new_failures", "FAILED"), ("new_errors", "ERROR")):
            results[key] = [brief(n) for n, s in b.items() if s == outcome and a.get(n) != s]
    rendered = json.dumps(results, indent=2, sort_keys=True) + "\n"
    (args.out / "summary.json").write_text(rendered)
    print(rendered, end="")


if __name__ == "__main__":
    main()
