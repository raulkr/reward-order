# Can we test 100 graders without writing 100 tests?

[Study and searchable results](https://raulkr.github.io/reward-order/graders-100/) · [JSON](../../docs/graders-100/results.json) · [CSV](../../docs/graders-100/results.csv) · [Check the published evidence](verify.py)

**Yes, for this sample of Python coding exercises.** We found evidence of 20 grading gaps across 100 structurally distinct test suites. The software selected the tasks and generated the changes. A human reviewed which changes actually broke a requirement. There are no task IDs or task-specific expected answers in the mutation engine.

## What the graders accepted

| Reviewed category | Graders | Evidence |
|---|---:|---|
| Required charts lost their data | 13 | We removed visible plot elements. A separate check confirmed populated axes became empty. Two tasks even accepted a missing plot object. |
| Missing numbers | 3 | Sales figures, fitted coefficients or forecast values were replaced with missing values. |
| Prices outside the specified interval | 1 | Adding 100 placed all prices outside both the written range and the example’s wider scale. |
| Missing return path | 1 | The function still wrote a CSV. Returning nothing instead of its path got full credit. |
| Incorrect decision logic | 2 | The published scripts accepted changed programs. Existing, newer tests rejected those programs and passed the original examples. |

Each grader counts once. The [BigCodeBench issue](https://github.com/harbor-framework/harbor-datasets/issues/389) covers 18 tasks. [Aider issue 27](https://github.com/Aider-AI/polyglot-benchmark/issues/27) covers two. We also filed [the earlier OfficeQA result](https://github.com/harbor-framework/harbor-datasets/issues/388) separately. That issue is outside this study. These are independent findings. Filing a report does not imply maintainer agreement.

**An example** — [task 1085](https://raulkr.github.io/reward-order/graders-100/#bigcodebench_1085) requests a word count and a bar chart. The tests accepted the counts alongside a blank chart and also alongside Python’s `None`. [Task 124](https://raulkr.github.io/reward-order/graders-100/#bigcodebench_124) illustrates a different failure. Its grader checks stored bar heights. Those heights still exist after the visible bars are detached.

## How much was automatic?

1. **Select and verify.** We used [Aider Polyglot](https://hub.harborframework.com/orgs/aider/datasets/aider-polyglot) and [BigCodeBench-Hard Complete](https://hub.harborframework.com/orgs/bigcode/datasets/bigcodebench-hard-complete) because both supply executable Python tests and local examples. We compared 527 local files against the published SHA-256 manifests for the 100 tasks. [All matched](hub_matches.json), including all test files. Version 1.0.0 was pinned by digest for each package.
2. **Run the controls.** Test each reference and a version parsed and rewritten by Python’s syntax tree library. Both got full credit on all 100 graders. The reference runs passed 1,047 pytest cases. A forced exception served as a negative control. Two suites lacked recorded return events, so we also inserted an exception at function entry. Both rejected it.
3. **Change outputs.** The [same code](change.py) can discard a return value, change scalars, truncate a sequence, reverse rows, shift numeric values, remove chart elements or clear axis labels. It records the kinds of changes actually executed. A no-op earns no flag. In a second container we reran the original and reformatted controls plus all 47 accepted changes across 28 flagged graders. The paired scores and event counts agreed.
4. **Challenge the flags.** Follow-ups substituted empty charts, returned no plot object, counted populated axes before and after edits, or replaced numeric table and array values with NaNs. The numeric follow-ups ran twice. A later scale check shifted all numeric tables and arrays from the seven eligible tasks by 100. Its 14 trials are included in v0.4.1. Of the 28 flagged suites we could connect 18 to a written requirement. The other ten remain inconclusive. For example, a helper can reverse text and its caller can reverse it back. An unordered collection can also be valid either way.
5. **Compare independent suites.** In a second experiment we also generated single-site arithmetic, constant, branch, comparison and return changes across all 33 Aider programs. We screened up to 100 edits per program, in syntax tree order. A local unittest run screened 1,486 variants. 1,325 failed, 142 survived and 19 child processes aborted under resource limits. This screen is separate from the shell grader runs.
6. **Check discrepancies.** We [compared Aider with Exercism](newer.py) at [bc30916](https://github.com/exercism/python/tree/bc30916671a93fdc615e953aa401233ef6a7e220/exercises/practice). Sixteen files were unchanged. For 17 changed suites we required the unedited example to pass both. Two were incompatible, leaving 15 eligible. Of 61 surviving variants checked against these suites, 59 also passed and two failed. Both disagreements repeated under [the original Harbor shell grader and the comparison test](explore.py). They added two cases beyond the first 28 flags.

The test scripts ran 1,043 times including controls, repeats and follow-ups. 1,042 returned scores. One altered robot-name run exceeded 55 seconds. We report that task separately. During development a helper file shadowed a standard Python module. We discarded the interrupted records, renamed the helper, required test collection and recollected all 17 affected primary tasks and affected follow-ups. Invalid attempts are excluded from the figures.

## Scope and interpretation

- **100 graders means 100 distinct test suites in two shared runner formats.** In the [previous study](../harbor-100/) the 100 tasks shared just five sets of Python scoring files. Here we fingerprinted only test bodies after dropping the generic existence check, replacing identifiers, attribute names and literal values and sorting bodies. The [100 normalized hashes](sample.json) differ. This detects many template copies, though it cannot establish semantic independence.
- **The selection was fixed before grading.** We used [this public dataset revision](https://github.com/harbor-framework/harbor-datasets/tree/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets). We selected the 33 eligible non-cipher Python Aider exercises with examples and 67 of 75 eligible BigCodeBench tasks. [The selector](choose.py) restricts prompts and imports for offline work, ranks by SHA-256 of `reward-order-grader-100-v1/<family>/<task>` and deduplicates normalized test bodies. The sample is concentrated in Python plotting and data processing. The counts cannot be extrapolated to Harbor as a whole.
- **The flags are automatic. The judgment is separate.** [Reviewer notes](review.json) explain the 20 decisions and are loaded only when assembling the study. Fourteen graders accepted the loss of plotted data. We classified 13 under charts because one prompt, 654, is less explicit about the visualization. We counted that task under missing fitted parameters. Four graders accepted all-missing numeric results, including 637, which was already counted under charts. Ten other flags remain for review, 69 tasks had no established discrepancy and one was partial.
- **These are grader checks.** The runner uses upstream `tests/test.sh` and the published tests in local, network-disabled Docker containers. It extracts the reference implementation from the BigCodeBench solution here-document or the Aider example. No model attempted any task. We used a common Python 3.12 Linux arm64 image with pinned dependencies. We did not rebuild every upstream agent image. We checked how controlled submissions score, without measuring actual agent error rates, training effects or leaderboard changes.
- **Coverage is bounded.** These two input formats needed adapters. Other languages, live services and subjective rubrics would need new support. Changing an internal variable or return value may leave the requested behavior intact. A retained reward is evidence to inspect. A rejected variant or a clean run cannot prove that a grader is correct.

## Tested fixes

[Validation records](../../docs/graders-100/fixes.json) include before and after scores, the proposed Git commits and links to the pull requests. The above audit still describes the unmodified upstream snapshot.

- [Aider PR 28](https://github.com/Aider-AI/polyglot-benchmark/pull/28) adds three existing Exercism cases. Both original programs passed. The two erroneous variants changed from full to zero credit.
- [Harbor datasets PR 390](https://github.com/harbor-framework/harbor-datasets/pull/390) changes 18 BigCodeBench test files. All 18 original and 18 reformatted solutions still passed. All 27 selected incorrect variants in the patch validation went from 1 to 0.
- [Harbor datasets PR 391](https://github.com/harbor-framework/harbor-datasets/pull/391) separately addresses two OfficeQA tasks from the earlier study. Both reversed lists changed from 1 to 0. The other 16 paired trials retained their scores.

**Correction for 503.** Our [initial release](https://github.com/raulkr/reward-order/releases/tag/v0.4.0) evaluated a +1 shift against the written [0, 1) price interval. Patch testing revealed that the worked example and reference use [0, 100). We tested a +100 shift twice against the original grader. All nine tests passed both times. This version uses that stronger evidence. The proposed test checks the wider interval pending clarification. The total of 20 gaps did not change.

The patches target particular cases. A populated chart can still have incorrect content. For 945, the finite-output check does not resolve a separate inconsistency involving the reference’s treatment of supplied data and the existing forecast trend test. The PRs are proposals for future revisions. The benchmark maintainers decide whether to adopt them.

## Reproduce

To validate the saved scores offline, run from this repository with Python 3.12.

```sh
python3 audits/graders-100/verify.py
```

For a fresh run, review the upstream scripts and use a machine with Git, curl, Python 3.12 and Docker. Fetches and image builds need network access. Keep the temporary directory outside the checkout. It contains benchmark reference material which should stay out of model training and public result files. Avoid Python optimization flags because the tooling uses assertions to check its inputs.

```sh
cd audits/graders-100
scratch=$(mktemp -d)
sh replay.sh "$scratch/replay"
```

To inspect a single primary run without executing the entire study, use a new temporary directory.

```sh
scratch=$(mktemp -d)
python3 fetch.py "$scratch/input"
docker build -t reward-order:mutate .
python3 run.py "$scratch/input" "$scratch/first" --only bigcodebench_1085
python3 hub_compare.py "$scratch/input" --ancillary > "$scratch/hub.json"
```

The [primary runner](run.py) uses the pinned roster and validates each test fingerprint. It starts a fresh container per task for each pass. Variations within a pass share the container. We reset the submission, copied tests, event log and verifier directory before each shell launch. The optional operator screen uses one resource-limited child per variant. Timing, randomized fixtures, platform packages and upstream availability can affect later replays. [The report builder](report.py) requires agreement on the flagged primary trials and checks the recorded evidence against the study’s review notes. A changed grader or a new study needs fresh review.

## Reading the files

The [JSON](../../docs/graders-100/results.json) contains the complete score records, change events, repeat checks, operator outcomes, comparison test names, source links and reviewer notes. The [CSV](../../docs/graders-100/results.csv) provides one row per grader. A blank score can indicate an inapplicable probe or timeout. In JSON, a timeout has a null reward. A successful mutation with an empty event map is excluded from the flags. Original prompts and answers are omitted.
