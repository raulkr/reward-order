## Data Engineering Bench

The [scanner](snow_scan.py) joins 234 public trials to 39 locked task digests. It reads all 84 files in their test directories and compares them against [Snowflake’s pinned master](https://github.com/Snowflake-Labs/data-eng-bench/tree/74d4bcd4192e1959754f683841f9f602b8bc86e1). Forty files differed across 39 tasks. After separately tracking two narrow Snowflake connection patterns, three tasks had other changes. Those patterns refer to host and schema settings for the Snowflake backend. This study runs DuckDB only. The rules cannot establish semantic equivalence of arbitrary connections.

- **Cart recovery.** [Snowflake PR #4](https://github.com/Snowflake-Labs/data-eng-bench/pull/4) corrected a [variable used to report the reward](https://github.com/Snowflake-Labs/data-eng-bench/blob/d36e89fdd1b601985910a7a11d5d1a0f3f5fc381/tasks/dbt-cart-abandonment-recovery/tests/test_outputs.py#L298). The historical grader computed the final reward, then tried to record it under an undefined variable. Pytest failed and the launcher wrote a zero. Every original replay reproduces the identical NameError. The six reconstructed submissions all passed after the upstream change.
- **Supplier scorecard.** [PR #17](https://github.com/Snowflake-Labs/data-eng-bench/pull/17) restricts numeric conversion to suppliers within scope. Two cost-variance checks recovered. Both attempts still failed other checks. The pass count stayed at three out of six.
- **FIFO inventory.** [PR #14](https://github.com/Snowflake-Labs/data-eng-bench/pull/14) changes the expected DuckDB results and adds a receipt-conservation check. The historical verifier assumes materialized tables. We built the seven required models before running each version and mounted each version’s own private fixture directory.

Each run uses a fresh offline Linux ARM64 container in the pinned Snowflake base image. A pair shares reconstructed project files. The data-agent adapter reads successful file calls, ignoring a rejected attempt to call an unavailable echo tool. The Jitto adapter applies reviewed literal edits. One supplier trace used a project-directory variable and the initial reconstruction targeted the wrong folder. After restoring the recorded working directory, we ran both grades again. Every reported pair requires the archived binary reward and named test-status vector to match exactly. This checks score reproducibility, not byte-for-byte equality of the original project. There was no new model inference.

From the repository root, use a fresh private working directory on an isolated disposable ARM64 Docker host. Set RAW to the trial archive cache. The scanner reads GitHub and Harbor. The grading command accepts only the reviewed source and archive hashes. Passing --ref HEAD to a separate scan checks future upstream changes without automatically executing them.

```sh
umask 077
work=$(mktemp -d)
audit=audits/upstream-1000
python3 "$audit/snow_scan.py" "$work/sources"
docker pull ghcr.io/snowflake-labs/data-eng-bench-base@sha256:44ba3dcf5690da2752aa8c0874ffe4c73b124ca0b61b8979b93fe2eb4643b5ca
python3 "$audit/snow_play.py" "$RAW" "$work/sources" "$work/runs"
cmp "$audit/snow_results.json" "$work/runs/snow_results.json"
```
