"""Independently rebuild the public roster from the two leaderboard submission files."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from uuid import UUID

from archives import ROOT, ENDPOINT, VERSION


def job_trials(url):
    import httpx
    job = str(UUID(url.rsplit("/", 1)[-1]))
    params = {"job_id": job, "page_size": 100}
    rows = []
    with httpx.Client(headers={"Harbor-API-Version": VERSION}, timeout=45) as client:
        for _ in range(20):
            r = client.get(ENDPOINT, params=params)
            r.raise_for_status()
            page = r.json()
            rows.extend(page["items"])
            if not page.get("next_cursor"):
                break
            params["cursor"] = page["next_cursor"]
    if len(rows) != page["total"] or any(row["job_id"] != job for row in rows):
        raise ValueError(f"Incomplete job {job}")
    return rows


def select():
    tasks = json.loads((ROOT / "provenance.json").read_text())["tasks"]
    sources = json.loads((ROOT / "submissions.json").read_text())
    roster = []
    for src in sources:
        with ThreadPoolExecutor(4) as pool:
            groups = list(pool.map(job_trials, src["jobs"]))
        cohort = [r for rows in groups for r in rows if
                  r["agent"]["name"] == src["agent"]
                  and r["agent"]["version"] == src["agent_version"]
                  and r["model"]["name"] == src["model_name"]
                  and r["model"]["reasoning_effort"] == src["reasoning_effort"]]
        if len(cohort) != 309 or len({r["id"] for r in cohort}) != len(cohort):
            raise ValueError("Unexpected source size")
        selected = []
        for r in cohort:
            task = r["task"]["name"].removeprefix("snowflake-labs/")
            if task not in tasks:
                continue
            digest = "sha256:" + tasks[task]["task_sha256"]
            if r["task"]["digest"] != digest or r["error_type"]:
                raise ValueError("Unexpected task version or error in trial")
            selected.append(dict(trial=r["id"], task=task, digest=digest,
                                 agent=src["agent"], job=r["job_id"], score=r["rewards"]["reward"]))
        if Counter(r["task"] for r in selected) != {task: 3 for task in tasks}:
            raise ValueError("Expected three attempts per task")
        print(src["agent"], "source", len(cohort), "selected", len(selected),
              "rewarded", sum(r["score"] for r in selected))
        roster.extend(selected)
    return roster


if __name__ == "__main__":
    expected = json.loads((ROOT / "roster.json").read_text())
    if sorted(select(), key=lambda r: r["trial"]) != sorted(expected, key=lambda r: r["trial"]):
        raise ValueError("Selected records differ from the frozen roster")
    print("All trial IDs, versions and archived scores agree with the roster.")
