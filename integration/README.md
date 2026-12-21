# Reward Order on GitHub

Run a grader against its supplied solution, make controlled changes to the returned answer, then check which changes still earn full credit. The [composite action](../action.yml) adds warnings and a job summary. It leaves the checkout unchanged and never opens issues or pull requests.

## Check changed Harbor tasks

Save this as `.github/workflows/grader-check.yml` in a benchmark repository. Use a disposable Linux runner with Docker, Bash, Git and Python 3.12. The image build needs network access. Task code runs in containers with networking disabled. Use trusted tasks and workflows, read-only repository permissions and no credentials or secrets in the test environment. Avoid `pull_request_target` and persistent runners for these jobs.

```yaml
name: Grader check
on: pull_request
permissions:
  contents: read
jobs:
  check:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: raulkr/reward-order@v0.6.0
        id: audit
        with:
          task-root: tasks
          base-sha: ${{ github.event.pull_request.base.sha }}
          policy: advisory
          jobs: '2'
      - uses: actions/upload-artifact@v4
        if: always() && steps.audit.outputs.report != ''
        with:
          name: grader-observations
          path: ${{ steps.audit.outputs.report }}
          if-no-files-found: error
```

The default `mode: tasks` finds current `task.toml` files recursively under `task-root` (default `tasks`, relative to the checkout). With a full 40-character `base-sha`, it selects tasks containing files in `git diff BASE...HEAD`. Deleted tasks and changes outside the task folders are ignored. Omit `base-sha` for a full scan, including after changes to shared code. `jobs` accepts 1–4 concurrent workers.

### Supported Python layouts

Each task needs a unique folder name, `task.toml`, and one of these layouts. The two listed test files must be the only entries in `tests/`.

| Layout | Reference | Verifier files |
| --- | --- | --- |
| UnitSyn | `solution/solution.py` | `tests/test.sh`, `tests/test_solution.py` |
| BigCodeBench | `solution/solve.sh` containing a single `cat > /workspace/solution.py << 'EOF'` block | `tests/test.sh`, `tests/test_outputs.py` |

The adapter extracts the Python reference, stages the tests and runs the original `test.sh` in a [shared Python image](../audits/graders-100/Dockerfile). It maps UnitSyn's `/app` to `/workspace`. The task's own Dockerfile and shell setup in `solve.sh` are skipped. Use self-contained tests with the [available dependencies](../audits/graders-100/versions.txt), a pytest-style count summary and a binary `/logs/verifier/reward.txt`. Each attempt has 55 seconds. Linked inputs, staged files over 2 MB or unexpected test files can fail the check.

The Python probes focus on return values of public functions and methods. The two controls run the reference and a version parsed and reprinted by Python. If an observed change still earns full credit, the action repeats the controls and that change. Inspect the instructions before deciding what to fix. For example, reversed rows might be correct if order is unspecified.

## Read the report

The `report` output is an absolute runner path to JSON containing the frozen rules commit, `summary` and `tasks`. Upload only that file. Other working files can include solutions and grader code. The action also exposes these step outputs.

| Output | Meaning |
| --- | --- |
| `total` | Tasks considered, including unsupported layouts |
| `alerts` | Tasks with a repeatable Python finding (`repeat`) or a dbt or Reasoning Gym flag (`flag`) |
| `incomplete` | Tasks classified as `control`, `error`, `partial`, `unsupported`, `unexercised` or `unstable` |
| `verdict` | First applicable value in order of precedence is `incomplete`, `review`, `clean` or `no_changes` |

The default `advisory` policy fails on execution errors, including a task in the `error` state. It allows review items and other incomplete states. `strict` also fails for any alert or incomplete task. A successful job can have alerts. A clean verdict covers only the probes exercised. In Python records, inspect `first`, `second`, `repeat_flags`, `partial` and `followups` for the underlying measurements. A repeated finding takes precedence over a missing follow-up score.

## Run locally or replay the holdout

Run these commands from the Reward Order checkout. Choose a new destination for each run. `--build` builds the probe images. You can omit it on subsequent runs with the matching local images.

```bash
# Scan a separate benchmark checkout.
python3 -EsB integration/check.py --workspace /path/to/benchmark \
  --tasks tasks --build --out /tmp/reward-order-local

# Fetch and replay the 77 locked Python tasks from Harbor Hub.
python3 -EsB integration/check.py --mode holdout-python \
  --build --out /tmp/reward-order-python
```

The [example workflow](../.github/workflows/reward-order-holdout.yml) runs `mode: holdout-python`. Both holdout modes use curl to download public inputs, verify them against the [locked manifest](../audits/holdout-100/plan.json) and ignore local task selection. To reuse an existing verified input directory, pass `--inputs PATH` to the CLI.

For `mode: holdout-all`, provide `dbt-source` pointing at the pinned Data Engineering Bench **tasks directory** and `gym-source` pointing at the pinned Reasoning Gym **repository root**. Use clean, trusted checkouts at the recorded revisions. The dbt image targets Linux ARM64, so other hosts need compatible emulation. The local DuckDB run requires no Snowflake credentials.

```bash
src=$(mktemp -d)
GIT_LFS_SKIP_SMUDGE=1 git clone --filter=blob:none --no-checkout \
  https://github.com/Snowflake-Labs/data-eng-bench.git "$src/dbt"
git -C "$src/dbt" sparse-checkout set tasks
GIT_LFS_SKIP_SMUDGE=1 git -C "$src/dbt" checkout --detach 74d4bcd4192e1959754f683841f9f602b8bc86e1
git clone https://github.com/open-thought/reasoning-gym.git "$src/gym"
git -C "$src/gym" checkout --detach e6afae9dd186f1590addfc58262f6d8fad031ba6
python3 -EsB integration/check.py --mode holdout-all --build \
  --dbt-source "$src/dbt/tasks" --gym-source "$src/gym" --out "$src/run"
```

A [separate ARM64 workflow](../.github/workflows/reward-order-data.yml) invokes the two underlying non-Python runners on the other 23 holdout tasks. It stores their measurements, including failed controls, in a separate artifact. The workflow is designed to finish if it can record all 23 observations. Use the report to distinguish execution failures from grading findings.

Of the three Action modes, only `holdout-all` attempts repairs. The existing generators recognize [dbt grouping constraints](../audits/harbor-repairs/data/grain.py) and [position-based word scoring](../audits/harbor-repairs/reasoning/repair_words.py). They work on disposable copies and can abstain. A validated proposal preserves full credit for the reference and reduces credit for a demonstrated edit in replay. Review its meaning and compatibility before adopting it. Python tasks have no automatic repair generator. See the [holdout protocol](../audits/holdout-100/PROTOCOL.md) for sampling and interpretation.
