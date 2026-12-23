# Replaying the monthly channel task

[Snowflake Labs PR #9](https://github.com/Snowflake-Labs/data-eng-bench/pull/9), merged 12 November 2026, already identified and fixed this error upstream. The public attempts used an earlier Harbor task digest. Here we measure how changing those expectations affects six historical scores.

### What changed

The first month has no previous month to compare. The first positive comparison therefore starts a streak at one. The original expected output counts an extra month for every positive streak. The [independent check](streak_check.py) recomputes growth from the stored revenue and applies the ordered decision rules. The [replay](monthly_replay.py) changes exactly 28 streak values and one resulting recommendation in the 51-row fixture. It leaves the project, test logic and all other cells untouched. The unused recommendation distribution constant also remains untouched in this experiment.

The corrected `ALL_ROWS_GROUND_TRUTH` assignment matches the [upstream assignment](https://github.com/Snowflake-Labs/data-eng-bench/blob/74d4bcd4192e1959754f683841f9f602b8bc86e1/tasks/dbt-monthly-channel-revenue/tests/test_outputs.py#L2014) byte for byte. The SHA-256 of the UTF-8 source segment obtained with `ast.get_source_segment` is `c55ee7300e36755e9ce9037fd09820117a95d49a2061a1989d94050e4494b915`. We kept the rest of the historical grader to isolate score impact.

### Which submissions ran

Three Jitto Build projects and three data-agent projects were reconstructed from recorded file writes. One Jitto Build trace also used three SQL string substitutions. The adapter reads those literal pairs, without running the recorded edit program. Tests run against the DuckDB project in a fresh container for each grade. The [runner](../replay-84/grade.py) disables networking, mounts only read-only inputs and runs the original test launcher. The [offline setup](../replay-84/inside.py) uses dbt dependencies already in the image. No new model inference is needed.

The runner requires an exact match to the original archive's named test outcomes before accepting a pair. This checks reconstruction fidelity but cannot establish a byte-identical workspace. The corrected suite checks only what its tests cover. The comparisons do not assess execution on the Snowflake backend or amend official scores.

### Reproduce

Use Python 3.12, curl and an isolated disposable Linux ARM64 Docker host. Use the private cache from `fetch.py`. Run these commands from the repository root with `RAW` set to the directory containing the trial archives.

```sh
umask 077
work=$(mktemp -d)
audit=audits/attempts-1000
task="$work/dbt-monthly-channel-revenue"
python3 "$audit/monthly_task.py" "$work"
python3 "$audit/streak_check.py" "$RAW" "$task" --roster "$audit/roster.json"
docker pull ghcr.io/snowflake-labs/data-eng-bench-base@sha256:44ba3dcf5690da2752aa8c0874ffe4c73b124ca0b61b8979b93fe2eb4643b5ca
python3 "$audit/monthly_replay.py" "$RAW" "$task" "$work/replay"
```

The final command writes `$work/replay/monthly.json`. Keep the working directory private. It contains raw logs and the recovered projects.
