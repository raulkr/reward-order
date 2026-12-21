# How much of a grader audit can we automate?

[Interactive results](https://raulkr.github.io/reward-order/harbor-repairs/) · [JSON with evidence](https://raulkr.github.io/reward-order/harbor-repairs/results.json) · [CSV summary](https://raulkr.github.io/reward-order/harbor-repairs/results.csv)

A customer risk report had 1,035 rows. Changing a single customer ID to duplicate another left all 11 tests green. Giving every row the same ID also passed. Adding one uniqueness check caught both changes, while the supplied report still passed.

We tested 65 Snowflake Data Engineering Bench verifiers and 35 Reasoning Gym scoring functions. We confirmed 20 grading gaps. Scripts generated 13 fixes and we wrote 7 individually. All 20 preserved full credit for the original answer and reduced credit for an incorrect answer on the pinned upstream code. Four pull requests cover 18 graders. A [separate change](https://github.com/Snowflake-Labs/data-eng-bench/pull/29) addresses project selection.

## What ran

| Stage | Data Engineering Bench | Reasoning Gym | Total |
| --- | ---: | ---: | ---: |
| Distinct graders | 65 | 35 | 100 |
| Original answers scored 1 | 62 | 35 | 97 |
| Usable comparisons on those answers | 61 | 35 | 96 |
| Flags on those comparisons | 15 | 13 | 28 |
| Confirmed current gaps on those comparisons | 12 | 6 | 18 |
| Additional gaps using corrected solutions | 2 | 0 | 2 |
| Generated scoring fixes | 11 | 2 | 13 |
| Individually written scoring fixes | 3 | 4 | 7 |

The runner generated changes from the submitted data or answer format. No separate hand-written negative test was needed for each grader. The audit agent checked each alert against the task, scoring implementation and source version. Of the 28 alerts with passing controls, 18 remained clear on current code. Four changes were consistent with the scoring policy, one scorer had already been fixed and five cases were inconclusive. A grader with no flag may still have other errors.

Three supplied data engineering solutions failed their original checks. We reran order intervals and inventory turnover with the newer upstream solution scripts and the original Harbor tests. The order interval report then passed with a repeated customer ID and the inventory report passed with a duplicated row. We count both separately from the direct comparisons. The marketing attribution mismatch was [already reported](https://github.com/Snowflake-Labs/data-eng-bench/issues/13). One other attempted change caused a fixture error after an empty table lost a column. We could not verify that any scoring assertion caught it.

### What the automation count means

* The generic probes detected the candidate errors. They used local Docker containers and real Harbor task verifiers. We ran no agent trajectories and measured no model accuracy.
* The [database generator](data/grain.py) finds explicit grouping rules, matches supported SQL queries or Python fixtures and drafts checks. The [word generator](reasoning/repair_words.py) matches a scoring loop and updates both its denominator and regression tests. The 13 generated changes include two discovered after updating the reference solutions. We developed these rules on the sample. This is an in-sample measure of how many edits could be reproduced by scripts. Independent performance on new benchmarks remains unknown.
* The other 7 edits required individual reasoning about the task. The three data changes cover report membership, grouped attribution totals and hidden warehouse keys. The other four address arithmetic, dates and grid handling. The audit agent inspected each diff and replayed both the reference and the changed output before submission.
* A lower score can be partial credit. Each patch addresses a demonstrated error. A uniqueness check alone cannot prove that every required customer is present. Each grader counts once, even if several examples failed.

### Why these benchmarks

We selected projects with recent external grading fixes merged by maintainers, including [Snowflake #17](https://github.com/Snowflake-Labs/data-eng-bench/pull/17) and [Reasoning Gym #609](https://github.com/open-thought/reasoning-gym/pull/609). The sample is deliberately selected for executable local tasks and does not estimate a Harbor-wide defect rate. No task ID overlaps the 210 earlier audits. We compared normalized Python verifier bodies for the 65 data tasks and scoring function bodies for the 35 reasoning tasks. Reasoning Gym uses a shared launcher. The two fingerprint definitions are documented separately.

## Proposed changes

* [Snowflake #28](https://github.com/Snowflake-Labs/data-eng-bench/pull/28) groups the data verifier checks for repeated keys, missing entities and duplicate rows. [Project location](https://github.com/Snowflake-Labs/data-eng-bench/pull/29) is a separate setup fix excluded from the scoring counts.
* [Reasoning Gym #622](https://github.com/open-thought/reasoning-gym/pull/622) handles extra words, [#623](https://github.com/open-thought/reasoning-gym/pull/623) addresses interval scoring and generation, and [#624](https://github.com/open-thought/reasoning-gym/pull/624) checks complete fraction expressions. Existing frozen duration examples need regeneration.
* We included the [grid](reasoning/grid.patch) and [signed number](reasoning/gsm.patch) diffs in this release only. Other contributors already had open changes to the same code in [#588](https://github.com/open-thought/reasoning-gym/pull/588) and [#603](https://github.com/open-thought/reasoning-gym/pull/603).

## Reproduce

The [data engineering guide](data/) covers the DuckDB runner, project setup, selection, individual patches and source hashes. The [reasoning guide](reasoning/) covers the four 424-input runs, 44 targeted regression tests and the separate 100-example time check. No live Snowflake backend was tested. The original tasks and solutions are fetched from their publishers during replay.

Run the following from the repository root with Python 3.10 or newer to verify the bundled evidence without Docker or network access.

```bash
python3 audits/harbor-repairs/verify.py
python3 -m unittest discover -s audits/harbor-repairs/data -p 'test_*.py' -q
```

[report.py](report.py) combines recorded results. [render.py](render.py) regenerates all three published files. Each CSV row shows one selected comparison. Blank scores mean unavailable measurements. JSON includes all recorded observations, versions and review decisions. In the data records, `hub` is the published package, `follow` is an additional run, `mainrun` and `fixrun` are the unmodified and patched upstream verifiers. A project-only fix has a separate `project_fix` record.
