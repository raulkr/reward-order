# Can the same rules find problems in another 100 graders?

[Interactive results](https://raulkr.github.io/reward-order/holdout-100/) · [CSV](../../docs/holdout-100/results.csv) · [All scores](../../docs/holdout-100/results.json) · [Use the GitHub Action](../../integration/)

We [published the protocol and the exact roster](https://github.com/raulkr/reward-order/commit/d6500fd5b2caec6181d5cb700c79ef742cc3ab98) before scoring. All 36 frozen files match [v0.5.0](https://github.com/raulkr/reward-order/tree/91172da3c739b1c22bdbd244ee892410d4deeff0). The new code selects changed folders, adapts file locations, runs the existing checks and reports evidence. No new probe or repair rule was written for this sample.

## Results

| Package | Graders | Completed | Scoring trials | Flagged | Confirmed |
| --- | ---: | ---: | ---: | ---: | ---: |
| TaskTrove UnitSyn Python v3 | 69 | 68 | 558 | 1 | 1 |
| Data Engineering Bench | 17 | 15 | 31 | 5 | 4 |
| BigCodeBench Hard Complete | 8 | 8 | 120 | 7 | 6 |
| Reasoning Gym Easy | 6 | 6 | 140 | 1 | 0 |
| **Total** | 100 | 97 | 849 | 14 | 11 |

The frozen checks flagged 14 of 100 new Harbor graders. Review confirmed that 11 gave full credit to wrong answers. Three runs were incomplete and 83 produced no flag. Neither repair generator proposed a patch.

A **confirmed gap** means a changed answer violated a requirement and still received full credit. We counted each grader once. Python flags required a second successful run of an observed change. The score table includes controls and follow-ups, so a trial count is different from the number of distinct edits. The total excludes the separate hosted replay. No models were run and no leaderboard scores were changed.

* Four BigCodeBench graders accepted empty plots. One of those four also accepted tables with the numeric data removed. Another task accepted missing numeric values, and a sixth accepted a missing dictionary. Reversing an unordered output in task 308 is allowed.
* UnitSyn 0270 gave full credit twice for an output pattern in reverse order. All six tests passed. The task explicitly specifies how many asterisks to put on each successive line.
* Four dbt reports lost the identities required to interpret their rows. One retained 3,558 rows but only one order-line ID. All 19 tests passed. We set aside a fifth case because the requirement for the final email scorecard was ambiguous.
* Reasoning Gym accepted eight variants of a logic answer with the same name and role assignments. Some violated formatting guidance. None demonstrated a different logical answer earning full credit.
* The supplied solution for UnitSyn 0213 referenced math.inf without importing math. All six tests failed on both control runs.
* Two dbt controls prevented comparisons. The cart verifier raised a NameError at line 298 while writing the reward. The product returns solution could not find its dbt profile. Both remain in the denominator. The verifier exception deserves separate attention.

The [review notes](review.json) describe every flag and incomplete run. The notes are interpreted judgments. The Action emits observations and leaves those judgments to the reader.

## How much transferred?

Six flagged graders fell in families with a repair generator. None qualified for an edit. Five dbt flags lacked the specific grouping language required by the [key-check generator](../harbor-repairs/data/grain.py). The Gym flag did not use the [word-scoring pattern](../harbor-repairs/reasoning/repair_words.py). The 77 Python suites have no generator. **Zero patches were drafted or validated.** The previous study drafted 13 of 20 repairs while developing its rules on those same tasks. That success rate did not transfer here. This sample has a different task mix and draws from what remained after selecting the easiest-to-match dbt language first.

## What was measured

The [roster](plan.json) includes dataset and task digests, input file digests, source revisions and distinct grader fingerprints. We excluded the earlier 310 IDs and previously recorded fingerprints. Fingerprints represent normalized test bodies for Python and dbt or the scoring method for Gym. Distinct bodies can share infrastructure and error patterns. Results describe this compatibility-selected set. They cannot estimate the rate of bad graders on Harbor, recall, or how often agents encounter these failures.

* [BigCodeBench](https://hub.harborframework.com/orgs/bigcode/datasets/bigcodebench-hard-complete) and [TaskTrove UnitSyn](https://hub.harborframework.com/orgs/openthoughts/datasets/tasktrove-exp-rpt-unitsyn-python-v3) used the original tests in the same dependency image. We staged the Python reference and used a path alias for UnitSyn. A return edit that did nothing cannot trigger a finding. A trial with full credit and no effect is common. The [action guide](../../integration/) describes the controls and environment.
* [Data Engineering Bench](https://hub.harborframework.com/orgs/snowflake-labs/datasets/data-eng-bench) used the supplied solution, pinned base image, local DuckDB and offline [dbt runner](../harbor-repairs/data/). It measured a materialized table before and after a single change. An unchanged row count can hide many omitted entities.
* [Reasoning Gym](https://hub.harborframework.com/orgs/reasoning-gym/datasets/reasoning-gym-easy) used six different scoring methods with a shared launcher. We ran [the released and pinned upstream versions](../harbor-repairs/reasoning/) for each. The 140 recorded scores include both versions.

## Reproduction

We ran the full sample locally on Apple silicon using Linux containers. The [Python replay](https://github.com/raulkr/reward-order/actions/runs/50758640565) and [data and logic replay](https://github.com/raulkr/reward-order/actions/runs/50759752026) on GitHub Actions matched 100 of 100 local records exactly, including comparisons of incomplete runs. This comparison includes the per-operation effects, test counts, repeats and control scores in the [Python artifact](../../docs/holdout-100/hosted.json), plus table measurements and scoring outcomes in the [ARM64 artifact](../../docs/holdout-100/hosted-data.json). GitHub ran the composite Action for 77 Python tasks and invoked its underlying runners directly for the other 23 on ARM64. A green advisory run can include alerts and failed controls. An [earlier attempt](https://github.com/raulkr/reward-order/actions/runs/50758166187) returned 77 execution errors. We [fixed Linux input permissions](https://github.com/raulkr/reward-order/commit/e5c0b89b94d9a8238c18653c46bd73ae772246e8) in the staging adapter and reran the same 77 IDs.

The local run used the three family runners in the integration separately. The single [full replay command](../../integration/#run-locally-or-replay-the-holdout) calls the same runners sequentially. With the published inputs, expect an execution error status because of the missing profile. Inspect the written report. Changes in platform or runtime can alter the results.

From the repository root, these commands check the evidence without network calls, credentials or task downloads.

```bash
python3 audits/holdout-100/verify.py
python3 -m unittest discover -s integration -q
git diff --exit-code v0.5.0 -- audits/graders-100 audits/harbor-repairs
```

The verifier checks the locked digests, roster, stored observations, Python repeat policy, hosted comparison, review coverage and CSV totals. It cannot certify the editorial decisions. To rebuild the publication from the original run directories, use the following command with a fresh destination. A new unexpected flag needs review before publication.

```bash
python3 audits/holdout-100/verify.py --observations /path/to/run \
  --hosted docs/holdout-100/hosted.json --data docs/holdout-100/hosted-data.json \
  --destination /tmp/report
```
