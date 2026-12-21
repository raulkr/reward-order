"""Reproduce a six-trial slice from public inputs and locked hashes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from urllib.parse import urlsplit

import components
import data_agent
import jitto
from archives import ROOT, download, inspect_archive, read
from grade import inventory
from prepare import DATA, apply, change, digest

sys.path.insert(0, str(DATA.parent / "reasoning"))
from fetch_gym import API, get, manifest


def prepare_one(work, task, pins):
    spec = json.loads((DATA / "results.json").read_text())["tasks"][task]
    meta = manifest("snowflake-labs/" + task, pins["task_sha256"])
    transfer = json.loads(get(f"{API}/versions/{meta['id']}/archive", api=True))
    addr = urlsplit(transfer["url"])
    if (addr.scheme != "https" or transfer["method"] != "GET" or
            not (addr.hostname or "").endswith((".supabase.co", ".harborframework.com"))):
        raise ValueError("Unexpected storage host")
    folder = work / "hub" / task
    (folder / "tests").mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(get(transfer["url"])), mode="r:gz") as tf:
        for path in ("tests/test_outputs.py", "tests/test.sh"):
            content = read(tf, path)
            if digest(content) != spec["hashes"][path]:
                raise ValueError(f"Unexpected hash for {path}")
            (folder / path).write_bytes(content)
    patch = (DATA / "patches" / (task + ".patch")).read_bytes()
    _, before, after = change(task, patch)
    _, updated = apply((folder / "tests/test_outputs.py").read_bytes(), before, after)
    if digest(updated) != pins["candidate_sha256"] or digest(patch) != pins["patch_sha256"]:
        raise ValueError("Unexpected patched verifier")
    (work / "patched").mkdir(exist_ok=True)
    (work / "patched" / (task + ".py")).write_bytes(updated)


def recover(work, row):
    uid = row["trial"]
    pin = json.loads((ROOT / "overlays.json").read_text())[uid]
    archive_pin = next(a for a in json.loads((ROOT / "archives.json").read_text())
                       if a["trial"] == uid)
    archive = work / "raw" / uid / "archive"
    archive.parent.mkdir(parents=True)
    download(uid, archive)
    if (digest(archive.read_bytes()) != archive_pin["archive_sha256"] or
            inspect_archive(row, archive) != archive_pin):
        raise ValueError(f"Archive mismatch {uid}")
    dest = work / "overlays" / uid
    if row["agent"] == "jitto-build":
        plan = jitto.plan(archive)
        if jitto.fingerprint(plan) != pin["plan_sha256"]:
            raise ValueError(f"Unexpected edit plan {uid}")
        materialize = jitto.sandbox if pin["method"] == "isolated_edits" else jitto.direct
        jitto.dump(materialize(plan), dest)
    else:
        files, _ = data_agent.reconstruct(archive)
        data_agent.save(dest, files)
    if inventory(dest) != pin["overlay_sha256"]:
        raise ValueError(f"Reconstruction mismatch {uid}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("index", type=int, choices=range(14))
    p.add_argument("--prepare-only", action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    work = args.work
    work.mkdir(exist_ok=False, parents=True)
    pins = json.loads((ROOT / "provenance.json").read_text())["tasks"]
    task = sorted(pins)[args.index]
    rows = [r for r in json.loads((ROOT / "roster.json").read_text()) if r["task"] == task]
    if len(rows) != 6:
        raise ValueError("Expected exactly six trials")
    prepare_one(work, task, pins[task])
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda row: recover(work, row), rows))
    print(task, "both graders and all six project hashes verified", flush=True)
    # The work directory stays private (0700). A Linux runner's container UID
    # differs from the checkout UID and has no DAC_OVERRIDE. Only make the
    # read-only mount sources accessible inside that private parent.
    for base in ("overlays", "hub", "patched"):
        for item in (work / base).rglob("*"):
            if item.is_symlink():
                raise ValueError("Unexpected symlink")
            item.chmod(0o755 if item.is_dir() else 0o644)
    if args.prepare_only:
        return
    subprocess.run([sys.executable, str(ROOT / "batch.py"), str(work / "hub"), str(work),
                    "--workers", "2", "--ids", *(r["trial"] for r in rows)], check=True)
    results = {}
    for row in rows:
        uid = row["trial"]
        run = work / "runs" / uid
        results[uid] = json.loads((run / "summary.json").read_text())
        results[uid]["failure_sites"] = components.check(
            work / "raw" / uid / "archive", run, pins[task]
        )
    (work / "observations.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
