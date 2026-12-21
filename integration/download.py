"""Download only the 100 committed, content-addressed Harbor inputs or a subset."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tarfile
from urllib.parse import urlsplit

from pinned import GYM, check, locked

sys.path.insert(0, str(GYM))
from fetch_gym import API, get, manifest


def download(root, rows):
    plan = locked()
    root.mkdir(parents=True, exist_ok=False)
    inventories = {}
    for family in sorted({r["family"] for r in rows}):
        dataset, revision = plan["datasets"][family]
        ds = manifest(dataset, revision)
        inventories[family] = {r["task_name"]: r for r in ds["tasks"]}

    def fetch(row):
        key = row["id"]
        ref = inventories[row["family"]][key]
        if ref["content_hash"] != row["task_sha256"]:
            raise ValueError("Harbor revision mismatch")
        version = ref["task_version_id"]
        transfer = json.loads(get(f"{API}/versions/{version}/archive", api=True))
        url = transfer["url"]
        parsed = urlsplit(url)
        if (
            transfer["method"] != "GET"
            or parsed.scheme != "https"
            or not (parsed.hostname or "").endswith(
                (".supabase.co", ".harborframework.com")
            )
        ):
            raise ValueError("Unexpected storage origin")
        with tarfile.open(fileobj=io.BytesIO(get(url)), mode="r:gz") as tar:
            if sorted(tar.getnames()) != sorted(row["files"]):
                raise ValueError("Unexpected archive contents")
            for path, digest in row["files"].items():
                entry = tar.getmember(path)
                if (
                    not entry.isfile()
                    or entry.size > 2_000_000
                    or Path(path).is_absolute()
                    or ".." in Path(path).parts
                ):
                    raise ValueError("Unexpected file")
                data = tar.extractfile(entry).read()
                if sha256(data).hexdigest() != digest:
                    raise ValueError("File hash mismatch")
                out = root / key / path
                out.parent.mkdir(exist_ok=True, parents=True)
                out.write_bytes(data)
                if path.endswith(".sh"):
                    out.chmod(0o755)
        check(root, row)

    with ThreadPoolExecutor(max_workers=4) as workers:
        list(workers.map(fetch, rows))
    print(
        "Verified",
        sum(len(r["files"]) for r in rows),
        "files in",
        len(rows),
        "tasks",
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument(
        "--families",
        nargs="+",
        choices=["bigcode", "unitsyn", "gym", "dbt"],
        default=list(locked()["datasets"]),
    )
    args = p.parse_args()
    download(args.dest, [r for r in locked()["tasks"] if r["family"] in args.families])
