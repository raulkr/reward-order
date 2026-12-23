# Measure the impact of an upstream grader change

The [GitHub Action](action.yml) asks whether a change to a grader would have changed the score of a real archived attempt. It compares Git blobs in `tasks/<name>/tests/` against the Harbor files used to grade the [1,000 selected attempts](../../audits/upstream-1000/roster.json). With replay enabled, it runs recognized verifier pairs on the same saved work, without calling an agent or updating a leaderboard.

## Run it on GitHub

In a checkout of Reward Order with Actions enabled, open **Actions → Compare an upstream benchmark → Run workflow**. Pick a benchmark and optionally supply an upstream tag, branch or full commit. A blank revision selects the upstream default branch. The [manual workflow](../../.github/workflows/grader-impact.yml) enables replay by default. Clear that box for a scan. The job summary lists changed tasks and shows the number of paired, gained, lost and excluded attempts by task. Download `grader-impact` for the JSON report.

To repeat the Data Engineering Bench comparison, run the following from a fork or checkout where you have workflow dispatch permission.

```sh
gh workflow run grader-impact.yml --ref main \
  -f benchmark=data-eng-bench \
  -f revision=74d4bcd4192e1959754f683841f9f602b8bc86e1 \
  -f replay=true
```

For Terminal-Bench 4.0, the [parallel study workflow](../../.github/workflows/upstream-replay.yml) distributes the fixed 4.0.0 to 4.1.0 comparison across runners. The composite action processes eligible groups sequentially on one runner.

## Use it in a benchmark repository

Save this workflow under `.github/workflows/` in a supported benchmark repository. The example scans the default pull request checkout whenever test files change. Set the matching profile in `benchmark`. The composite action defaults to scan only. Set `replay: 'true'` on a trusted runner to measure score changes.

```yaml
name: Grader impact
on:
  pull_request:
    paths: ['tasks/*/tests/**']
permissions:
  contents: read
jobs:
  compare:
    runs-on: ubuntu-24.04-arm
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: raulkr/reward-order/integration/upstream@v0.9.0
        id: audit
        with:
          benchmark: data-eng-bench
          replay: 'false'
      - uses: actions/upload-artifact@v4
        with:
          name: grader-impact
          path: ${{ steps.audit.outputs.report }}
          if-no-files-found: error
```

The optional `checkout` input is a workspace-relative path to the benchmark repository, defaulting to `.`. The optional `commit` input accepts `HEAD` or a full 40-character lowercase SHA already available in that checkout. The comparison always starts from the archived Harbor baseline. A pull request may therefore show an earlier change already present on its base branch.

Use an ephemeral Linux ARM64 runner with Git, Bash and Python 3.12. Replay needs Docker, network access to fetch public archives, sources, packages and images, and space for those downloads. Grading containers run without network access. Keep secrets out of the job and upload only the report. Temporary files can contain agent work and private download links.

## Scope and interpretation

| Profile | Tasks | Attempts | Coverage in the study |
| --- | ---: | ---: | --- |
| `terminal-bench-4.0` | 10 | 620 | Saved artifacts, 4.0.0 against 4.1.0 |
| `data-eng-bench` | 39 | 234 | Reconstruct dbt projects for three changed graders, skip 36 connection-only edits on DuckDB |
| `enterprise-2.0` | 42 | 84 | Detect rubric edits, defer scoring to the prescribed model judge |
| `terminal-bench-2.1` | 62 | 62 | Compare grader files only |

Each task records its archived digest, attempt count, changed paths and route. The scan covers additions, deletions and byte changes, including fixtures. It ignores the working tree, file mode changes, prompts, shared dependencies and files outside the selected test directories. A `ready` task matches a reviewed set of file hashes. Unrecognized edits appear as `unreviewed-tree` and require new reviewed hashes and a compatible adapter before replay. Other routes are `unchanged`, `missing`, `connection-only` and `judge-required`. A checkout with every selected task missing fails the scan.

The `report` output points to JSON with the resolved commit, task records, summary and, on replay, per-attempt results. The action exposes these counts as step outputs.

| Output | Meaning |
| --- | --- |
| `attempts` | Archived attempts in this profile |
| `changed-tasks` | Tasks with at least one changed file, including deletions. The JSON key is `changed_tasks`. |
| `eligible` | Attempts on tasks routed to replay |
| `paired` | Attempts with saved work, a reproduced baseline and a score from the new grader |
| `gained`, `lost` | Paired attempts going from 0 to 1 and 1 to 0, respectively |
| `unpaired` | Attempted comparisons excluded from the paired count |

A scan with zero pairs gives no evidence about score changes. On replay, divide `gained + lost` by `paired` when that denominator is positive. Check the per-attempt status for missing work, replay errors or baseline mismatches. Terminal-Bench checks the archived binary reward. Data Engineering Bench additionally checks the original per-test outcomes. A changed reward measures the effect of the verifier revision. Establishing which score is correct requires reviewing the task and its evidence. See the [study protocol](../../audits/upstream-1000/PROTOCOL.md).

## Run locally

From the Reward Order root, scan a benchmark checkout or run the offline fixture tests.

```sh
python3 -IB integration/upstream/impact.py data-eng-bench /path/to/data-eng-bench impact.json
python3 -IB integration/upstream/test_impact.py
```

For replay, install `httpx==0.28.1` in a virtual environment and add `--replay` to the first command using that environment's Python. The same runner and isolation guidance applies.
