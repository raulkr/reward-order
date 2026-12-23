# Auditing 1,000 real Harbor grading decisions

[Interactive report](https://raulkr.github.io/reward-order/attempts-1000/) · [CSV](../../docs/attempts-1000/results.csv) · [JSON](../../docs/attempts-1000/results.json) · [Six paired scores](monthly.json) · [Frozen plan](https://github.com/raulkr/reward-order/blob/7635e71/audits/attempts-1000/PROTOCOL.md)

We found **seven well-supported false rejections on three tasks**. Each was reviewed at least twice with AI assistance. These are the authors’ judgments on archived versions. No official scores were changed. Five submissions on one task changed score in controlled replays. Three of those five are included in the seven.

| Release | Tasks | Trials | Pass | Reject | Flagged | Counted errors |
|---|---:|---:|---:|---:|---:|---:|
| Enterprise-Bench L1/L2 2.0 | 40 | 400 | 325 | 75 | 47 | 3 |
| Data Engineering Bench | 50 | 300 | 198 | 102 | 79 | 3 |
| Terminal-Bench 4.1 | 15 | 120 | 80 | 40 | 34 | 1 |
| Terminal-Bench 2.1 | 15 | 120 | 116 | 4 | 3 | 0 |
| Vetto Terminal Tasks Open | 10 | 60 | 38 | 22 | 14 | 0 |
| Total | 130 | 1,000 | 757 | 243 | 177 | 7 |

## What we can automate

1. **Collect and link.** [Fetch](fetch.py) a fixed [roster](roster.json) of completed attempts. We checked 1,000 unique archive hashes, task names, lock digests and rewards. All included trajectories. 880 trial IDs matched directly. All 120 Terminal-Bench 4.1 archive IDs differed from their Hub IDs. We linked them by exact trial name and start time to millisecond precision using [Hub metadata](hub.json). No replacements. Three Snowflake attempts per agent came from [submission 10](https://github.com/Snowflake-Labs/data-eng-bench/pull/10) and [submission 20](https://github.com/Snowflake-Labs/data-eng-bench/pull/20) on each selected task. The other sources are public leaderboard row IDs. The 14 tasks from our [earlier replay](../replay-84/) are excluded.
2. **Recompute the decision.** [One screen](screen.py) read required marks on 400 judge reports, individual CTRF results on 252 trials and pytest log summaries on 348. All 1,000 binary outcomes followed the recorded marks. This only checks aggregation. We separately searched identical judge inputs within a version for inconsistent binary outcomes and found none. An exploratory exact-count parser applied to 140 judge records. Presence of the target numerals agreed with 120 passes and 20 failures. A numeral can appear in the wrong place.
3. **Prioritize.** We grouped rejected attempts with identical nonempty sets of failed test names or required criterion numbers within the same task digest. That grouped 169 attempts into 49 clusters. Ten logs reported test errors. Two additional heuristics surfaced five rejected answers with table totals that reconcile and four potential misunderstandings of excluded items. Overlaps yield 177 unique attempts, all rejections. A flag alone says nothing about fault. A test name or criterion can group together different mistakes.
4. **Check the work.** We used targeted AI-assisted review, including a second review before counting a decision. We read the instructions, saved work and competing explanations and wrote task-specific checks for the strongest examples. Review depth varied. We did not independently regrade all attempts or obtain blinded human labels. The scripts reproduce observations. [Review decisions](report.py) are explicit annotations. Six counted cases are in the queue. The workbook case came from reading individual failures. Two heuristics and the version comparison were developed after inspecting cases. Their observed coverage is in-sample, and the review also examined cases outside the queue.

This is a purposive sample of five releases across four benchmark families. The attempts are clustered by task and agent. It includes eight task names from an earlier Terminal-Bench 4.1 diagnostic study. We found no definitive false passes. The search was weighted toward rejections. Unflagged submissions and passing checks can still contain mistakes. The count supports neither an estimate of prevalence nor a detector precision or recall claim.

## What the evidence shows

Indices below are zero-based positions in the frozen roster. Individual links open the trial index.

| Task | Indices | Evidence | Conclusion |
|---|---|---|---|
| Enterprise · eng-l1-a | [6](https://raulkr.github.io/reward-order/attempts-1000/#trial-e6e9b643-dd5d-47df-a8d9-f01797847892), [7](https://raulkr.github.io/reward-order/attempts-1000/#trial-255cea7e-968a-49dc-bb67-b8d78596ca37) | The judge described totals of 239 and 241. The 18 grouped rows respectively sum to 245 and 237. The individual rows add 14 and 22. Saved query results corroborate both summaries. The five other required criteria passed. | Two arithmetic errors. |
| Enterprise · eng-l1-a | [8](https://raulkr.github.io/reward-order/attempts-1000/#trial-611924f4-2f36-4eea-9ef8-04287d8b92b8) | The sole failed requirement lets the agent choose the cutoff. Archived timestamps establish that all 22 individually listed items predate the 237 summarized items. The judge used a preferred list length and asserted an age inversion. | One rule and ordering error. |
| Snowflake · dbt-monthly-channel-revenue | 550–552 | The answer key adds one to every positive growth streak. A reset month cannot be positive. The corrected key changes exactly 28 streaks and one downstream decision. All three projects went from 93/95 to 95/95. We checked setup and SQL for other disqualifiers. | Three wrong rejections. |
| Terminal-Bench 4.1 · fin-saccr-rwa | [725](https://raulkr.github.io/reward-order/attempts-1000/#trial-0198c396-102f-5639-8460-e7685955830b) | The [literal search](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/fin-saccr-rwa/tests/checks.py#L563-L581) misses 11 of 13 IDs. Every one of 15 formula references resolves to the correct source and cached display. The [instructions](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/fin-saccr-rwa/instruction.md#L28) permit formulas. All other 23 tests passed. | One wrong rejection. |

[Enterprise checks](enterprise.py) verify the arithmetic, dates and recorded joins. [Workbook checks](tb4_workbook.py) inspect XML, resolve references and verify totals without executing the workbook. These are targeted checks, distinct from the generic screen. The seven decisions share four mechanisms across three tasks.

### Why five score changes count as three wrong rejections

[Snowflake PR #9](https://github.com/Snowflake-Labs/data-eng-bench/pull/9) already diagnosed and fixed the monthly task upstream. The archived Harbor 1.0.0 grader still contains the older key. Our contribution is a [paired replay](MONTHLY.md) of the six historical attempts. Both graders received identical reconstructed agent files. The original reproduced all 570 named outcomes, with 557 tests passing. The corrected key raised that to 568. Five binary scores went from zero to one. One stayed at zero.

* Indices 550–552 have explicit evidence for the required setup. We count these three.
* Indices 554 and 555 also changed from zero to one. Their traces show working profiles, but leave a required environment setting unverified. One also has an unguarded denominator. We report their observed score changes separately.
* Index 553 went from 92 to 93 checks passing. Separate classification and recommendation issues remain. A real grading defect can coexist with a justified zero.

A follow-up [version comparison](version_scan.json) checked one file, `tests/test_outputs.py`, on all 50 Data Engineering tasks against [the pinned upstream commit](https://github.com/Snowflake-Labs/data-eng-bench/tree/74d4bcd4192e1959754f683841f9f602b8bc86e1). Every file differed by bytes. Only the monthly task had changed lines outside two narrowly defined Snowflake host and schema patterns. The [filter](version_scan.py) is specific to this DuckDB comparison. Those settings can matter for other backends. The comparison did not cover task text, other files or changes after that commit.

### Cases left open

Four additional rejections involve interpretation. At 5 all 22 pairs share the correct component, but the judge objected to a title tie-break. At 58 all 143 mappings agree with two other structured queries and all 18 qualifying rows match the reference. The judge objected to the retrieval method. At 384 and 395 the judge appears to treat excluded examples as added answers. We kept all four outside the seven. The ledger distinguishes these from test errors, incomplete evidence and unresolved specification questions. It includes four possible false passes at 936–939 involving ASCII versus Unicode. The expected alphabet was unclear.

## Reproduce

From the repository root with Python 3.12, check all public totals and render output without credentials or downloads. The first command checks all trial links, digests recorded as matching, flags, annotations and paired outcomes for internal consistency. The second compares the report to the rendered HTML.

```sh
audit=audits/attempts-1000
python3 "$audit/report.py"
python3 "$audit/render.py"
```

To regenerate [the automated observations](screen.json) and check the named cases from public archives, install httpx in an isolated environment and keep the cache private. Access depends on the original host. The compressed trial archives took about 691 MiB locally. The archive reader never executes agent commands. For actual containerized paired grading, follow [the separate replay instructions](MONTHLY.md).

```sh
umask 077
python3 -m venv .audit-venv
. .audit-venv/bin/activate
python3 -m pip install httpx==0.28.1
work=$(mktemp -d)
export RAW="$work/raw"
python3 "$audit/fetch.py" "$RAW"
python3 "$audit/screen.py" "$RAW"
python3 "$audit/enterprise.py" "$RAW"
python3 "$audit/tb4_workbook.py" "$RAW"
python3 "$audit/monthly_task.py" "$work"
python3 "$audit/streak_check.py" "$RAW" "$work/dbt-monthly-channel-revenue"
```

The optional version comparison uses curl and git. Fetches are pinned to the study manifests and a specific upstream commit.

```sh
python3 "$audit/sources.py" "$work/source"
GIT_LFS_SKIP_SMUDGE=1 git clone --no-checkout https://github.com/Snowflake-Labs/data-eng-bench.git "$work/snow"
python3 "$audit/version_scan.py" "$work/source/tasks" "$work/snow" "$work/scan.json" --manifests "$work/source/manifests"
cmp "$work/scan.json" "$audit/version_scan.json"
```

The public results omit raw trajectories, answers, signed URLs, workbooks and recovered projects. `predicted` is the outcome inferred from recorded marks. `replay_after` is blank except for the six local runs. `screened` means no published adjudication. Run `report.py --write` followed by `render.py --write` to rebuild the public artifacts.
