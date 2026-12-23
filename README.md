# Reward Order

Does an agent grader give a better plan more credit? This small Python tool checks scores from saved submissions. It tests ties, strict ordering and expected values. A Harbor adapter can run labeled JSON reports through a task's real verifier.

Try the [test scheduling problem](tasks/ci-budget/instruction.md). Two different plans cover 53 risk points in 18 minutes. A third plan covers 52. A grader that rewards every feasible plan gives them the same score. A grader that accepts just one reference plan rejects a second optimum. Both would pass a reference solution and an empty submission.

## Did upstream grader changes move real scores?

[Explore 1,000 new trials](https://raulkr.github.io/reward-order/upstream-1000/) · [Use the GitHub Action](https://github.com/raulkr/reward-order/tree/v0.9.0/integration/upstream) · [JSON](https://raulkr.github.io/reward-order/upstream-1000/results.json) · [CSV](https://raulkr.github.io/reward-order/upstream-1000/results.csv) · [Reproduce the study](https://github.com/raulkr/reward-order/tree/v0.9.0/audits/upstream-1000)

We compared 153 task directories on four Harbor benchmark releases with their archived graders. **12 of 633 comparable scores rose from zero to one.** The other 621 stayed the same. Six gains came from a reward-writing bug that Snowflake had already fixed. Six came from revised music harmony rules. This selected sample measures score changes only. No official rewards changed.

The GitHub Action matches changed grader files to historical attempts, reruns reviewed versions in offline containers and reports which scores moved. New grader versions require review before execution. [Terminal-Bench run](https://github.com/raulkr/reward-order/actions/runs/51279974606) · [Data Engineering Bench run](https://github.com/raulkr/reward-order/actions/runs/51280764313)

## What changed on 1,000 real Harbor attempts?

[Explore the audit](https://raulkr.github.io/reward-order/attempts-1000/) · [JSON](https://raulkr.github.io/reward-order/attempts-1000/results.json) · [CSV](https://raulkr.github.io/reward-order/attempts-1000/results.csv) · [Method and code](https://github.com/raulkr/reward-order/tree/v0.8.0/audits/attempts-1000) · [Paired results](https://raulkr.github.io/reward-order/attempts-1000/monthly.json)

We screened 1,000 public submissions across 130 tasks on five benchmark releases. Targeted AI-assisted review found **seven well-supported false rejections on three tasks**. Exploratory rules flagged 177 submissions, including six of the seven. The seventh was a workbook with valid formulas. This selected sample cannot estimate a benchmark-wide error rate.

In a separate comparison within that sample, changing just the monthly revenue answer key to match [Snowflake PR #9](https://github.com/Snowflake-Labs/data-eng-bench/pull/9) moved five of six local scores from zero to one. Three are among the seven above. Two lack complete setup evidence. No official scores changed.

## Replaying 84 real agent attempts

[Explore all 84 attempts](https://raulkr.github.io/reward-order/replay-84/) · [JSON](https://raulkr.github.io/reward-order/replay-84/results.json) · [CSV](https://raulkr.github.io/reward-order/replay-84/results.csv) · [Method and code](https://github.com/raulkr/reward-order/tree/v0.7.0/audits/replay-84) · [GitHub run](https://github.com/raulkr/reward-order/actions/runs/50772176030)

We reconstructed 84 Data Engineering Bench attempts from two public submissions and ran 14 grader fixes against them. **None of 83 comparable scores changed.** All 55 passes and 28 comparable failures kept their grades. We excluded one archived setup error. The 14 deliberately broken examples lost credit in a separate experiment. These results measure the effect of the fixes on this sample. They do not establish whether each submission was correct.

Run `python3 audits/replay-84/verify.py` to check the evidence offline. The [replay workflow](.github/workflows/replay-84.yml) supports the two archived submissions using reviewed adapters.

## GitHub Action and a 100-grader holdout

[Install the Action](integration/) · [Explore results](https://raulkr.github.io/reward-order/holdout-100/) · [Method](audits/holdout-100/) · [JSON](docs/holdout-100/results.json) · [CSV](docs/holdout-100/results.csv)

Add `raulkr/reward-order@v0.6.0` to a pull request workflow to review changed Python Harbor tasks. It runs the supplied reference and controlled changes in Docker, adds warnings to the job and writes a JSON report. The [workflow example](integration/#check-changed-harbor-tasks) covers permissions and supported layouts.

The frozen checks flagged 14 of 100 new Harbor graders. Review confirmed that 11 gave full credit to wrong answers. Three runs were incomplete and 83 produced no flag. Neither repair generator proposed a patch. The [Python replay](https://github.com/raulkr/reward-order/actions/runs/50758640565) and [data and logic replay](https://github.com/raulkr/reward-order/actions/runs/50759752026) on GitHub Actions matched 100 of 100 local records exactly, including comparisons of incomplete runs. The sample was selected for compatibility. Run `python3 audits/holdout-100/verify.py` to verify the evidence offline.

## Repairing Harbor graders

[Repair study](https://raulkr.github.io/reward-order/harbor-repairs/) · [Method and source](audits/harbor-repairs/) · [JSON evidence](docs/harbor-repairs/results.json) · [CSV](docs/harbor-repairs/results.csv)

We tested 65 Snowflake Data Engineering Bench verifiers and 35 Reasoning Gym scoring functions. We confirmed 20 grading gaps. Scripts generated 13 fixes and we wrote 7 individually. All 20 preserved full credit for the original answer and reduced credit for an incorrect answer on the pinned upstream code. Four pull requests cover 18 graders. A [separate change](https://github.com/Snowflake-Labs/data-eng-bench/pull/29) addresses project selection.

The sample shares no IDs with the earlier 210 tasks. Repair rules were developed on the sample. Run `python3 audits/harbor-repairs/verify.py` for the offline checks.

## 100 different Harbor graders

[Interactive study](https://raulkr.github.io/reward-order/graders-100/) · [Method and source](audits/graders-100/) · [JSON evidence](docs/graders-100/results.json) · [CSV](docs/graders-100/results.csv)

One mutation engine tested 67 BigCodeBench-Hard Complete and 33 Aider Polyglot Python suites. All 100 have different normalized test bodies. We found 20 grading gaps using generated changes and manual review. Ten additional flags remain inconclusive. One altered program timed out. This selected sample cannot estimate a general failure rate.

Run `python3 audits/graders-100/verify.py` to check the published evidence offline. See [BigCodeBench issue 389](https://github.com/harbor-framework/harbor-datasets/issues/389) and [Aider issue 27](https://github.com/Aider-AI/polyglot-benchmark/issues/27).

[Tested patch results](docs/graders-100/fixes.json) · [Aider PR 28](https://github.com/Aider-AI/polyglot-benchmark/pull/28) · [BigCodeBench PR 390](https://github.com/harbor-framework/harbor-datasets/pull/390) · [Earlier OfficeQA PR 391](https://github.com/harbor-framework/harbor-datasets/pull/391)

The proposed changes kept all 20 reference solutions passing and rejected all 29 incorrect variants replayed for this study. The OfficeQA tests are separate.

## 100 tasks across five Harbor benchmarks

[Interactive study](https://raulkr.github.io/reward-order/harbor-100/) · [Methods and reproduction](audits/harbor-100/) · [JSON](docs/harbor-100/results.json) · [CSV](docs/harbor-100/results.csv)

The graders passed 400 basic checks. Targeted changes earned full credit for 10 opposite-sign quantities, two reversed SQL rankings and two reversed OfficeQA lists. These 14 cases trace to three shared rules. Two came from follow-up tests. A local DABstep parser change rejected all 11 sign reversals, including one category code, and left 89 other scores unchanged.

Run `python3 audits/harbor-100/scorecard.py` to inspect the recorded results. The sample covers selected versions of DABstep, BIRD SQL, OfficeQA, ARC-AGI-2 and SpreadsheetBench Verified.

## Ten real Terminal-Bench graders

[Interactive audit](https://raulkr.github.io/reward-order/) · [Full report and source links](audits/terminal-bench-4.1/) · [Observations](audits/terminal-bench-4.1/results.json)

The same MusicXML score passed, failed and passed again under different internal filenames. A workbook lost credit after a cosmetic tab rename. We checked ten tasks at Terminal-Bench v4.1.0 using six complete grader scripts and four focused tests. The independent study includes all controls and limits. Run `python3 audits/terminal-bench-4.1/scorecard.py` for the full-grader comparisons using the published observations.

## Run in seconds

Python 3.10 or newer is sufficient to check recorded scores. No model credentials or services are required.

```sh
git clone https://github.com/raulkr/reward-order.git
cd reward-order
python3 reward_order.py checks/ci-budget.json results/observed.json
python3 audit_ci.py
python3 -m unittest
```

The first command after entering the repo checks eight [Harbor scores](results/observed.json) against 15 assertions. The second enumerates all 4,096 subsets of the 12 suites in the fixed example, using a separate hand-coded cost and coverage table. It also simulates three deliberately faulty grading policies. The third runs the unit tests.

## What happened

| Fixed CI plan | Expected reward | Observed in Harbor |
|---|---:|---:|
| First optimum | 1 | 1 |
| Different optimum | 1 | 1 |
| Same plan reordered | 1 | 1 |
| Feasible, one point below optimum | 52 / 53 | 0.981132 |
| Smoke and database tests only | 12 / 53 | 0.226415 |
| Over time, missing prerequisite, duplicate suite | 0 each | 0 each |

All 15 assertions passed. Of 4,096 canonical subsets, 256 were feasible. The local comparison found 45 score levels including zero, two best plans and zero mismatches. This enumeration calls the task's scoring function directly. Eight controls were evaluated end to end in Docker. The [local sensitivity test](results/exhaustive.json) caught each of three intentionally introduced mistakes. Those are constructed examples.

## Check your own scores

Copy [the contract](checks/ci-budget.json). Give each case a name, an optional expected score and an explanation. Relations are triples with an operator of `=`, `>` or `<`. Use a second JSON file mapping the exact same names to numbers between zero and one. Add a `report` field per case only if using the Harbor adapter. For example, these two files require a tie and a strict improvement.

```json
{"cases":{"a":{},"b":{},"c":{"expected":0}},"relations":[["a","=","b"],["b",">","c"]]}
```

```json
{"a":0.85,"b":0.85,"c":0}
```

Run `python3 reward_order.py contract.json scores.json`. Default absolute tolerance is 1e-9. Strict improvements must exceed that tolerance. Exit 0 means passed, 1 means an assertion failed, 2 means invalid inputs. Keep your private labeled examples outside this repository. An expert still has to decide which alternatives should tie and which constraints invalidate a plan.

## Run in Harbor

Tested with Python 3.12, Harbor 0.30.0 and Docker Desktop on ARM64. The Docker Compose tasks turn off networking inside the running containers. Initial image builds require access to the rolling python:3.12-slim tag. Use a trusted checkout. The controls use no model API.

```sh
uv venv --python 3.12
. .venv/bin/activate
uv pip install harbor==0.30.0
harbor run -p tasks -a oracle -n 2
harbor run -p tasks -a nop -n 2
python harbor_controls.py checks/ci-budget.json --out observed.json
```

With Harbor installed you can also run the reference solutions directly from Git.

```sh
harbor run --repo raulkr/reward-order@v0.1.0 -a oracle -n 2
```

For a different trusted single-task directory pass `--task-dir PATH` to harbor_controls.py. It starts one trial per case using the supplied report. The adapter assumes a preexisting, writable /app/output directory, one small report.json artifact and a scalar reward named reward. Keep reports small enough for a shell argument. Failed trials interrupt the batch. Review logs under jobs/ before retrying. Use the standalone checker for other layouts.

## Three public smoke tests

| Synthetic task | What the grader checks | Reference | Empty | One agent attempt |
|---|---|---:|---:|---:|
| [CI budget](tasks/ci-budget) | Distinct risk coverage under dependency and time constraints | 1 | 0 | 1 |
| [Packet triage](tasks/packet-triage) | Six packet routes, 16 comment decisions and evidence IDs | 1 | 0 | 1 |
| [Catalog migration](tasks/catalog-migration) | Exact changes across two 1,000-row exports | 1 | 0 | 1 |

[Trial summary and artifact hashes](results/pilot.json) · [Scheduling report](results/ci-budget.json) · [Packet report](results/packet-triage.json) · [Catalog report](results/catalog-migration.json)

Each attempt used a fresh Codex subagent without prior task context. A local relay sent the task instruction to that agent and its shell commands to Harbor's Docker environment. This was a manual pilot with one attempt per task. The relay and original live sessions are outside this release. The reference, empty and fixed-report runs are reproducible. Model identity and token use were unrecorded. The results say little about relative agent ability.

The initial catalog grader gave both the agent and reference zero. It looked for /logs/artifacts/report.json. The declared artifact was restored to its source path /app/output/report.json. Harbor regraded the same saved reports after the correction. Both received one. The packet report also passed before and after tightening the path check. The two binary graders now distinguish an explicit rejection from an unexpected checker error.

These synthetic tasks and solutions are public. Use them for smoke tests. Keep fresh cases private for evaluation. This is an independent project with no official Terminal-Bench affiliation.

## Context

[Harbor Git datasets](https://docs.harborframework.com/datasets/git-repos) and [artifact regrading](https://docs.harborframework.com/jobs/regrade) provide the execution layer. [Repo2RLEnv RFC 0032](https://huggingface.github.io/Repo2RLEnv/rfcs/0032-frontiersmith-recipe/) describes why a single success target cannot cover graded feasible alternatives. [Terminal-Bench 4.1](https://www.tbench.ai/news/terminal-bench-4-1) documents score changes after verifier fixes. This pilot uses its own fixtures and has yet to be tested on external private graders.
