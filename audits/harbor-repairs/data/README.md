# Snowflake Data Engineering Bench

The audit uses [65 different verifiers](results.json) from the public [Harbor dataset](https://hub.harborframework.com/orgs/snowflake-labs/datasets/data-eng-bench). The source comparison is pinned to [74d4bcd](https://github.com/Snowflake-Labs/data-eng-bench/tree/74d4bcd4192e1959754f683841f9f602b8bc86e1). The published package and current repository differ. Source links describe the repository snapshot. Each record also identifies the separate Harbor archive and individual files by digest.

## What ran

1. We downloaded the 103-task release with Harbor and verified the files against its public manifests. [choose.py](choose.py) excluded tasks with extra Dockerfile setup and tasks without an identifiable SQL model in the solution, instructions and tests. It removes docstrings, replaces names and constants, then rejects repeated verifier syntax trees. The eligible pool has 82 entries. We prioritized grouping language, then row-based checks and then task ID. The sample is purposive.
2. [run.py](run.py) starts an isolated Docker container for each task. It supplies the published base image for the local `dbt-bench-base` name used in the release. The selected Dockerfiles add no other setup. We used the local DuckDB backend and the image's existing dbt packages. The offline launcher skips `dbt deps` and executes real dbt builds. Where a cleanup step invokes a missing DuckDB CLI, a [small adapter](duckdb-cli.py) passes the unchanged SQL on stdin to the installed DuckDB Python library.
3. [check.py](check.py) runs the supplied solution and the task’s own `tests/test.sh`. It deletes the reward file between attempts. A failed reference is reported separately. For passing controls the script finds a populated output, preferring a final model frequently named in the tests. It attempts one edit, then reads the materialized table to check that the edit took effect. A missing reward, a build failure or an unchanged output cannot establish false acceptance.
4. `collapse` sets a naturally unique candidate column to its minimum and leaves all other values intact. `pair` changes only the largest key to the smallest. `double` appends one copy of an existing row when a single key is unavailable. When no candidate has any data, `omit` drops one column and checks the changed schema. A unique column in a reference table does not establish that it must be unique. The instruction has to support that conclusion. Model selection and an unordered LIMIT 1 can vary with data and execution order.
5. For explicit requirements, [grain.py](grain.py) maps grouping phrases to verifier fixtures or SQL queries. [replay_fixes.py](replay_fixes.py) checks accepted edits, drafts supported patches, and can rerun the current and patched scripts. The generator was developed after observing the pattern. Unsupported edits go to review. No publishing step is automated. An output’s size can match the reference and still omit customers. A uniqueness check alone cannot guarantee that every key is the right one.

The original Harbor order-interval solution failed a lifecycle test. We used only the updated solution from the pinned source in a second run, keeping the original grader unchanged. It first passed, then still passed with one repeated ID. Both the initial failed reference and the corrected comparison are in the record. The stockout report hides its warehouse and variant IDs. Its separately written check compares its size to the count of distinct non-null source pairs. This catches an extra record but cannot rule out a simultaneous omission and duplication.

## Follow-up runs

* The inventory turnover solution produced 181 days against a 180-day limit. Running the upstream solution with the original tests restored the positive control. It also exposed the accepted duplicate. The reviewed repair requires one row per SKU and warehouse, based on the repeated grouping in the inventory and metrics instructions.
* The initial customer tiers attempt selected an unrelated table with the same name in the base database. The runner now resolves ambiguous names using the schema named by the verifier. The repeated ID was then caught.
* In workforce analytics, the only dbt command in the verifier reruns the models near the end of grading. Initially even the proposed assertion passed, because it saw the previous table. We added a rebuild before grading when the dbt call first occurs in an idempotency test. The final runs use the materialized change before any assertions. The earlier attempts remain in the data for comparison.
* The base image selects a 2,332-model project for price elasticity. The original run exceeded the 480-second limit of our local runner. The solution and instructions specify a five-model project at `/app/dbt_project`. Setting the verifier's supported `DBT_PROJECT_DIR_DUCKDB` to that location restored the control. The recorded replay does this automatically. The separate [project patch](patches/dbt-price-elasticity.patch) runs on the original image defaults. We exclude this setup change from scoring fixes.
* In cross-sell, the output was empty. The column removal caused fixture errors, so we could not assess the grading check. A second test of marketing mix ran out of memory on a rebuild. No additional claim is based on that run.
* The running balance check promised the same customer count across two reports and compared only total rows. We added a customer set comparison. The paid search verifier used sets for an exact reconciliation and lost duplicate rows. We added a count check against its grouped source. These two fixes and the stockout count required individual edits. The other database patches are reproducible with the generator, including those based on corrected solutions.

## Replay

Use Python 3.12, Git, curl, patch, the Harbor CLI and Docker. The recorded [Linux ARM64 base image](https://github.com/Snowflake-Labs/data-eng-bench/pkgs/container/data-eng-bench-base) is pinned by platform digest. A different platform may require Docker emulation. The checkout can skip Git LFS because the image already includes the database. No Snowflake credentials are needed. Run from this folder and use new destination names for fresh runs.

```bash
harbor datasets download snowflake-labs/data-eng-bench@sha256:de31878dba7e5a9aad85dc8276820b0a20ab593aed46ff93dfbbbdb6007ec995 -o local
GIT_LFS_SKIP_SMUDGE=1 git clone --filter=blob:none --no-checkout https://github.com/Snowflake-Labs/data-eng-bench.git source
git -C source sparse-checkout set tasks
GIT_LFS_SKIP_SMUDGE=1 git -C source checkout --detach 74d4bcd4192e1959754f683841f9f602b8bc86e1
python3 -m unittest -q test_grain
python3 replay.py local/data-eng-bench evidence --source source/tasks --tasks dbt-customer-risk-scoring
```

Omit `--tasks` for all 65, using a fresh output folder. Omit `--source` to check only the original package. The script verifies the file hashes, applies [the recorded patches](patches/) to disposable copies and compares results. It reports differing scores and table measurements. The trial records include only measured outputs, counts and digests. They contain neither the source database nor complete solutions.

## Generate new proposals

The following commands repeat the selection process and run the detector independently of our saved scores. The last command writes proposed edits to new files. Remove `--generate-only` to run eligible before-and-after comparisons as well. The current and patched runs are separate offline containers. Validate the task requirement before offering any change upstream.

```bash
python3 hub.py
python3 choose.py local/data-eng-bench hub > pool.json
python3 run.py pool.json local/data-eng-bench trial --tasks dbt-price-elasticity --use-solution-project
python3 run.py pool.json local/data-eng-bench trial --workers 2 --limit 65
python3 replay_fixes.py pool.json trial local/data-eng-bench source/tasks proposals before after --generate-only
```

The fresh sweep uses only passing controls and therefore omits the two failed references that were corrected separately. To generate proposals from those follow-up observations, rerun `replay_fixes.py` with the replay’s `evidence/follow` in place of `trial`. In a complete replay, each generated patch must match the recorded verifier digest. Each generated and individual patch is applied to a disposable copy before running its tests.

Only use trusted source trees as inputs. [Snowflake’s license](Snowflake-LICENSE) and [notice](Snowflake-NOTICE) apply to the upstream material in the proposed changes.
