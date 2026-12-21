import json, subprocess, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://api.harborframework.com/functions/v1/api/v1/packages"
HEADER = "Harbor-API-Version: 2026-12-07.websocket-trial-summary-relay-url-leaderboards"


def manifest(name, sha):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", name) or not re.fullmatch(
        r"[a-f0-9]{64}", sha
    ):
        raise ValueError("Unexpected package identifier")
    url = f"{API}/{name}/versions/sha256:{sha}/manifest"
    data = json.loads(
        subprocess.check_output(
            [
                "curl",
                "-q",
                "-fsS",
                "--retry",
                "3",
                "--max-time",
                "30",
                "--max-filesize",
                "3000000",
                "-H",
                HEADER,
                url,
            ]
        )
    )
    if data["content_hash"] != sha or data["visibility"] != "public":
        raise ValueError(name)
    return data


PIN = "de31878dba7e5a9aad85dc8276820b0a20ab593aed46ff93dfbbbdb6007ec995"


def getall(folder):
    folder.mkdir(exist_ok=True)

    def get(name, sha, filename):
        path = folder / (filename + ".json")
        if not path.exists():
            data = manifest(name, sha)
            path.write_text(json.dumps(data, indent=2))
        return json.loads(path.read_text())

    data = get("snowflake-labs/data-eng-bench", PIN, "dataset")

    def task(t):
        return get(
            t["organization_name"] + "/" + t["task_name"],
            t["content_hash"],
            t["task_name"],
        )

    with ThreadPoolExecutor(5) as pool:
        return list(pool.map(task, data["tasks"]))


if __name__ == "__main__":
    print(len(getall(Path("hub"))))
