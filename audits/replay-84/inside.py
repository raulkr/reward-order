"""Run inside a disposable DuckDB container. Never run a trajectory or solve.sh."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import yaml

PROJECT = Path("/app/dbt_models_duckdb")
# These two tasks read existing materializations before any verifier rebuild.
PREBUILD = {
    "dbt-product-sales-velocity": [
        "stg_order_lines__sales", "int_product_daily_sales",
        "int_product_monthly_sales", "int_product_sales_metrics",
        "product_sales_velocity",
    ],
    "workforce-analytics": [
        "models/staging/hr", "models/intermediate/hr", "models/marts/hr",
    ],
}


def prepare():
    # No task-specific files are COPYed into v1 images for these 14 tasks.
    lock = yaml.safe_load((PROJECT / "package-lock.yml").read_text())["packages"]
    shutil.copytree("/overlay/app", "/app", dirs_exist_ok=True)
    # One standalone HR project declares the same pinned dbt_utils as the
    # benchmark image. Install that exact locked dependency offline only.
    packages = Path("/app/dbt_project/packages.yml")
    if packages.is_file():
        requested = yaml.safe_load(packages.read_text())["packages"]
        if requested:
            dep = {"package": "dbt-labs/dbt_utils", "version": "1.3.3"}
            if requested != [dep] or {**dep, "name": "dbt_utils"} not in lock:
                raise RuntimeError("Unsupported standalone dbt dependency")
            shutil.copytree(PROJECT / "dbt_packages/dbt_utils",
                            packages.parent / "dbt_packages/dbt_utils")
            print("Using image's locked dbt-labs/dbt_utils 1.3.3", flush=True)
    profiles = Path("/overlay/root/.dbt/profiles.yml")
    if profiles.is_file():
        Path("/root/.dbt").mkdir(exist_ok=True)
        shutil.copyfile(profiles, "/root/.dbt/profiles.yml")
    if not (PROJECT / "dbt_packages/dbt_utils").is_dir():
        raise RuntimeError("Missing image dependency")
    # Same offline shim as the reference control study. dbt_utils is preinstalled.
    folder = Path("/tmp/offline")
    folder.mkdir()
    launcher = folder / "dbt"
    launcher.write_text(
        '#!/bin/sh\nif [ "$1" = deps ]; then exit 0; fi\nexec '
        + shutil.which("dbt") + ' "$@"\n'
    )
    launcher.chmod(0o755)
    os.environ.update(
        DBT_SEND_ANONYMOUS_USAGE_STATS="false",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        RAYON_NUM_THREADS="2",
        PATH=f"{folder}:{os.environ['PATH']}",
    )


def main():
    task = sys.argv[1]
    prepare()
    build = None
    if task in PREBUILD:
        build = subprocess.run(
            ["dbt", "run", "--select", *PREBUILD[task]], cwd=PROJECT
        ).returncode
    reward = Path("/logs/verifier/reward.txt")
    reward.unlink(missing_ok=True)
    code = subprocess.run(["bash", "/tests/test.sh"], cwd="/app").returncode
    raw = reward.read_text().strip() if reward.is_file() else ""
    print("\nGRADE " + json.dumps({
        "build_exit": build, "exit": code,
        "reward": int(raw) if raw in ("0", "1") else None,
    }), flush=True)


if __name__ == "__main__":
    main()
