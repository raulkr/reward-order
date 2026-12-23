# How often did upstream grader revisions change a real score?

[Interactive report](https://raulkr.github.io/reward-order/upstream-1000/) · [Trial data](../../docs/upstream-1000/results.json) · [CSV](../../docs/upstream-1000/results.csv) · [Use the GitHub Action](../../integration/upstream/)

We followed 1,000 public attempts across 153 tasks, 48 jobs and four benchmark releases. On the same saved work **12 of 633 comparable rewards changed from zero to one**. None moved the other way. The remaining 621 kept the same score. This is a retrospective sample selected partly for known revisions and available artifacts. The 1.90% change rate describes this sample only. No leaderboard or submission was edited.

| Release | Attempts | Tasks | Changed task directories | Sent to replay | Pairs | Old passes | New passes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Terminal-Bench 4.0 to 4.1 | 620 | 10 | 10 | 620 | 615 | 380 | 386 |
| Data Engineering Bench | 234 | 39 | 39 | 18 | 18 | 3 | 9 |
| Enterprise-Bench 2.0 | 84 | 42 | 1 | 0 | 0 | — | — |
| Terminal-Bench 2.1 | 62 | 62 | 0 | 0 | 0 | — | — |
| **Total** | **1,000** | **153** | **50** | **638** | **633** | **383** | **395** |

## Two different reasons for higher scores

- **Cart recovery, six of six.** [Snowflake PR #4](https://github.com/Snowflake-Labs/data-eng-bench/pull/4) merged on August 6, 2026. Three attempts on September 29 and three on November 12 still used an older verifier that failed with an undefined variable while saving the reward. We reproduced the same error and the original recorded zero every time. [The correction](https://github.com/Snowflake-Labs/data-eng-bench/blob/d36e89fdd1b601985910a7a11d5d1a0f3f5fc381/tasks/dbt-cart-abandonment-recovery/tests/test_outputs.py#L298) let all six reconstructed projects pass. The remaining edits in this grader were to unused Snowflake connection settings. This is strong evidence of six affected scores from one previously fixed defect. [Details and limits](SNOW.md).
- **Music harmony, six of 61.** The task prompt stayed identical. The revised grader allows certain held leading tones and recognizes additional seventh chords. All six newly accepted scores passed 13 checks. The result establishes sensitivity to the rules. It cannot settle whether every piece was musically correct. [Failure categories and source lines](MUSIC.md).

The other 11 replayed tasks had no binary changes. Supplier scorecard recovered two checks. FIFO inventory went from 245 passing checks out of 300 to 263 out of 306. A changed test outcome can leave the final reward unchanged.

## What ran automatically

The [integration](../../integration/upstream/) compares all Git blobs in the selected test directories against the frozen baseline and maps each task to its prior attempts. The archived [scan outputs](plans/) are scan-only, so their paired totals are zero. Reviewed hashes route to a replay adapter. An unknown revision is reported for review. The GitHub Action has no permission to change upstream repositories. No model inference was used for scoring.

- **144 unchanged.** The [2.1 control](tb21_scan.json) had no changed test files. [Enterprise-Bench](pins.json) had 82 attempts with unchanged rubrics. The [rubric edit in PR #182](https://github.com/devrev/enterprise-bench/pull/182) covered two more attempts that need a model judge. We did not estimate those scores.
- **216 connection changes only.** [Snowflake scan](snow_scan.json) found 36 tasks whose edits affected two known patterns for connecting to the Snowflake backend. These DuckDB runs were skipped. This filter does not guarantee semantic equivalence.
- **638 sent to replay.** All 620 Terminal-Bench attempts used task-specific output path lists. The other 18 required dbt reconstruction. Five Terminal-Bench archives lacked the requested output, two on production planning, two on photonic routing, one on music harmony. Their zeros are excluded from comparisons. No substitutes were drawn.
- **633 comparable.** Every retained pair reproduced the recorded binary reward and produced an unambiguous second score. The 18 dbt projects additionally reproduced the original per-test results. Overall coverage was 633 of 1,000 screened attempts and 633 of 638 sent to replay. No causality or correctness inference follows from a score delta alone.

We selected releases and tasks, reviewed the permitted versions, established the output contracts and investigated the changes. Nine Jitto projects needed trace-specific reconstruction. The other nine projects used the data-agent adapter. The 615 comparable Terminal-Bench attempts used stored outputs directly. An automated rerun of supported versions still depends on these choices. Adapting a new benchmark remains manual work.

## Evidence and verification

The [protocol](PROTOCOL.md) and [frozen roster](roster.json) define the sample. We checked [archive hashes, task locks, recorded rewards and trajectories](archives.json) locally. 635 attempts matched internal UUIDs and 365 matched a trial name and start time within one millisecond. Neither IDs nor archive or trajectory hashes overlapped the two earlier studies. The earlier 1,000 trajectory hashes require the earlier raw cache to reproduce the full check.

The [Terminal-Bench GitHub run](https://github.com/raulkr/reward-order/actions/runs/51279974606) used a smoke test and 19 parallel shards. Each pair used the same saved inputs and common Python environment, with fresh test processes and reset working directories. We compared the [620 summaries](tb_results.json) against input hashes rebuilt locally from the pinned archives. We also checked 40 local comparisons on eight tasks and reran all 62 music trials locally. The direct archive hash guard in the released runner was added after the matrix run. Failed setup attempts during development are excluded. See [source verification](TB_SOURCES.md) and [container dependencies](../terminal-bench-4.1/images/).

The [Data Engineering Bench GitHub run](https://github.com/raulkr/reward-order/actions/runs/51280764313) exercised the composite Action directly. All 18 GitHub results matched the local run, including the project hashes and named tests. The [18 summaries](snow_results.json) preserve named check results and the reward-writing error indicator. The two replay systems use separate checks. They do not reproduce a complete original VM or rerun the agents.

### Verify the public data offline

Run these from the repository root using Python 3.12 and Git. The report command fails on disagreement with the checked-in page or data. It validates the cohort joins, scan routes, archived baselines and arithmetic. It does not rerun the graders.

```sh
python3 -IB integration/upstream/test_impact.py
python3 -IB audits/upstream-1000/verify_ci.py
python3 -B audits/upstream-1000/report.py
```

The CSV and JSON use the same rows. Fields `recorded`, `baseline`, `replay` and `delta` denote the published score, reproduced original score, revised score and revised minus original. Only matched rows contain the last three. `status` gives the outcome or exclusion reason. `route` is the initial scan decision. `input_sha256` identifies the saved-file bundle or reconstructed project inventory. File paths and exact commit hashes live in the [scan reports](plans/).

### Verify with the original inputs

Use an isolated disposable host. The public archives require about 9 GiB of private disk space. Keep them, signed links, agent outputs and logs out of published artifacts. Install `httpx==0.28.1` in a virtual environment. Rerun the fetch command to retry partial downloads. Supply `--previous /private/earlier-cache` to the archive check for the additional trajectory comparison.

```sh
umask 077
work=$(mktemp -d)
audit=audits/upstream-1000
python3 "$audit/fetch.py" "$work/raw"
python3 "$audit/verify_archives.py" "$work/raw"
python3 "$audit/check_inputs.py" "$work/raw"
```

See the [integration instructions](../../integration/upstream/) for GitHub and local replay. The [matrix workflow](../../.github/workflows/upstream-replay.yml) fans out the pinned Terminal-Bench comparison. With a fresh run ID and all 19 artifacts still available, check the downloaded summaries against the release.

```sh
gh run download "$RUN_ID" -R raulkr/reward-order --dir "$work/summaries"
python3 "$audit/assemble.py" "$work/summaries"
```

The [GitHub artifact inventory](ci.json) records GitHub’s ZIP digest, run, commit and the digest of each downloaded JSON file. The offline CI check reconstructs the JSON and verifies those file digests. Workflow artifacts expire. The release includes the sanitized comparisons and pinned manifests for independent inspection. All numbers describe these historical versions and these attempts.
