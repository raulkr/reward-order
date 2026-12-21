"""Fetch and validate the public inputs for the 84-trial replay. No account needed."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import tarfile
import time
from urllib.parse import urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parent
ENDPOINT = "https://api.harborframework.com/functions/v1/api/v1/trials"
VERSION = "2026-12-07.websocket-trial-summary-relay-url-leaderboards"
CAP = 128 << 20


def read(tf, name):
    members = [m for m in tf.getmembers() if m.name == name]
    if len(members) != 1 or not members[0].isfile() or members[0].size > 16 << 20:
        raise ValueError(f"Missing or unexpected archive member {name}")
    return tf.extractfile(members[0]).read()


def download(uid, path):
    import httpx
    for attempt in range(3):
        try:
            res = httpx.get(f"{ENDPOINT}/{uid}/artifacts", params={"artifact_type": "archive"},
                            headers={"Harbor-API-Version": VERSION}, timeout=45)
            res.raise_for_status()
            meta = res.json()
            addr = urlsplit(meta["url"])
            if (addr.scheme != "https" or not addr.hostname or
                    not addr.hostname.endswith((".supabase.co", ".harborframework.com"))):
                raise ValueError("Unexpected storage host")
            with httpx.stream("GET", meta["url"], headers=meta.get("headers") or {},
                              timeout=60, follow_redirects=False) as response:
                response.raise_for_status()
                content = bytearray()
                for block in response.iter_bytes():
                    content.extend(block)
                    if len(content) > CAP:
                        raise ValueError("Oversized archive")
            path.write_bytes(content)
            return
        except (httpx.HTTPError, ValueError, KeyError):
            if attempt == 2:
                raise RuntimeError(f"Download failed for {uid}") from None
            time.sleep(2 ** attempt)


def inspect_archive(row, path):
    with tarfile.open(path, "r:gz") as tf:
        result = json.loads(read(tf, "result.json"))
        task = result["task_id"]
        if (row["trial"] != result["id"] or task["name"] != row["task"]
                or task["org"] != "snowflake-labs" or row["digest"] != task["ref"]
                or row["score"] != int(read(tf, "verifier/reward.txt"))
                or row["score"] != result["verifier_result"]["rewards"]["reward"]):
            raise ValueError("Archive metadata disagrees with roster")
        logs = read(tf, "verifier/test-stdout.txt")
        trajectory = read(tf, "agent/trajectory.json")
        extra = [m for m in tf.getmembers() if m.isfile() and m.name.startswith("artifacts/")]
        saved = "absent"
        if extra:
            if len(extra) != 1 or extra[0].name != "artifacts/manifest.json":
                raise ValueError("Unexpected artifact files")
            manifest = json.loads(read(tf, "artifacts/manifest.json"))
            if not manifest or any(item.get("status") != "empty" for item in manifest):
                raise ValueError("Expected an empty manifest")
            saved = "empty"
        if b"DuckDB" not in logs or not json.loads(trajectory).get("steps"):
            raise ValueError("Unexpected run type")
        return {"trial": row["trial"], "snapshot": saved,
                "archive_sha256": sha256(path.read_bytes()).hexdigest(),
                "trajectory_sha256": sha256(trajectory).hexdigest(),
                "test_log_sha256": sha256(logs).hexdigest()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--workers", default=4, type=int)
    args = p.parse_args()
    os.umask(0o077)
    rows = json.loads((ROOT / "roster.json").read_text())

    def get(row):
        uid = str(UUID(row["trial"]))
        folder = args.raw / uid
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "archive"
        if not path.exists() and not args.offline:
            download(uid, path)
        return inspect_archive(row, path)

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(get, rows))
    dest = args.raw / "manifest.json"
    pins = ROOT / "archives.json"
    if pins.is_file() and json.loads(pins.read_text()) != results:
        raise ValueError("Archives differ from published study")
    dest.write_text(json.dumps(results, indent=2) + "\n")
    print(f"{len(results)} trial archives checked")


if __name__ == "__main__":
    main()
