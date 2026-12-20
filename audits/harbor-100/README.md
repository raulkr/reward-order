# When a wrong answer gets full credit

[Explore all 100 tasks](https://raulkr.github.io/reward-order/harbor-100/) · [JSON](../../docs/harbor-100/results.json) · [CSV](../../docs/harbor-100/results.csv) · [Run the scorecard](scorecard.py)

We tested five sets of Harbor-format graders by submitting controlled final answers. **All 400 basic checks behaved as expected. More specific changes exposed 14 cases of full credit for answers that contradicted a requested quantity or order.** These cases trace to three shared grading rules. Twelve came from the main experiment and two from an exploratory follow-up.

This is an independent functional audit of particular versions. The sample cannot estimate the frequency of grading errors across Harbor, model behavior or leaderboard impact. We made no submissions to leaderboards and used no model calls to generate solutions. The benchmark authors have not been asked to endorse our classifications.

## The results

| Benchmark | Tasks | What changed | Result | Interpretation |
|---|---:|---|---|---|
| DABstep | 20 | Reverse the sign of 11 nonzero numeric strings | 11 accepted | 10 fees or changes contradict the quantity. One category code is a separate review item. |
| BIRD SQL | 20 | Invert an explicit sort on 2 tasks. Double every row on 18 others. | All accepted | Two direct order mismatches. Duplicate rows reflect the set metric. |
| OfficeQA | 20 | Flip 17 signs or drop one entry from each of 3 lists | All 20 rejected | Three additional list reversals passed. Two prompts specify order explicitly. |
| ARC-AGI-2 | 20 | Change a cell to a boolean if 0 or 1 occurs, otherwise quote a digit | 10 booleans accepted, 10 strings rejected | Schema concern. The local output prompt is less specific than the canonical grid format. |
| SpreadsheetBench Verified | 20 | Clear a nonempty cell inside the scored range | 19 changes rejected | The remaining range had nothing to clear. We excluded it from the 19. |

### 1. Dropping a sign changes the meaning

The DABstep [number extractor](https://github.com/harbor-framework/harbor-datasets/blob/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets/dabstep/dabstep-2463/tests/scorer.py#L31-L39) reads magnitude without a leading sign. Three questions ask about fees and seven ask for changes, including [this fee delta](https://github.com/harbor-framework/harbor-datasets/blob/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets/dabstep/dabstep-2463/instruction.md#L4-L6). An increase and an equal-sized decrease received the same credit. We counted both directions of sign reversal across tasks. The eleventh numeric-looking string represents a merchant category code. We separated it because identifiers need their own comparison policy. Six case swaps and one alternate zero format passed. Both list omissions failed.

We tested a [candidate change](followup.py) in temporary copies of the DABstep grader. It captures an optional leading sign in the numeric match. **All 11 sign reversals changed from pass to fail. All other 89 scores stayed the same**, including 20 references and 20 equivalent answers. This is a small regression test of one parser change. Before adoption, test signed currencies, hyphenated identifiers, scientific notation, rounding and more varied real outputs. No upstream code was modified.

### 2. A set cannot represent rank

BIRD [compares sets of returned tuples](https://huggingface.co/datasets/harborframework/harbor-datasets/blob/82d1fb0c144d28b1fd9852006cee0a39e74bd4a8/datasets/bird-bench/student_club__1405/tests/evaluate.py#L32-L38). The [budget question](https://huggingface.co/datasets/harborframework/harbor-datasets/blob/82d1fb0c144d28b1fd9852006cee0a39e74bd4a8/datasets/bird-bench/student_club__1405/instruction.md#L7) requests ascending order. The [member spending question](https://huggingface.co/datasets/harborframework/harbor-datasets/blob/82d1fb0c144d28b1fd9852006cee0a39e74bd4a8/datasets/bird-bench/student_club__1456/instruction.md#L7) requests descending order. The fixture returned four rows for the first and three for the second, with distinct sort keys within each. Our changed queries preserved all rows and reversed the ranking. Both earned full credit. For explicitly ranked tasks, check the sort keys and allow ties. Decide separately whether repeated rows change meaning. This is a gap between the prompt and the set metric, even if intended for parity.

### 3. Keeping every number can still lose the answer

OfficeQA passed all main checks, including rejecting all 17 scalar sign reversals. We examined [how it matches multiple values](https://github.com/harbor-framework/harbor-datasets/blob/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets/officeqa/officeqa-uid0057/tests/reward.py#L303-L352) and then tried an extra reversal on **all three list answers**. Each earned full credit.

- [uid0057](https://github.com/harbor-framework/harbor-datasets/blob/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets/officeqa/officeqa-uid0057/instruction.md#L1) asks for a chronological series. All 12 positions were wrong by more than 1% after reversal.
- [uid0101](https://github.com/harbor-framework/harbor-datasets/blob/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets/officeqa/officeqa-uid0101/instruction.md#L1) specifies the sequence of three metrics. Two positions moved outside the 1% tolerance.
- [uid0150](https://github.com/harbor-framework/harbor-datasets/blob/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets/officeqa/officeqa-uid0150/instruction.md#L1) implies an order. We left it for review.

For ordered vectors, parse the requested positions and check tolerance independently in each. Keep unordered matching for genuinely unordered answers.

## How we counted

Each task received five submissions in order. We supplied the stored reference output, a meaning-preserving edit, a clearly wrong control, a missing output and one targeted change. Two passes through 100 tasks made **1,000 primary grader calls**. All 500 paired scores matched. The final change on spreadsheet 414-20 copied the reference unchanged, so 99 of 100 fifth submissions actually changed the output. Passing a modification can be correct, as with case changes. The separate OfficeQA follow-up added 3 × 2 calls. The DABstep candidate added 100 × 2 calls to a modified local copy. Candidate results never enter the original grader counts. A separate verification run on freshly downloaded files reproduced all 603 records of individual scores in one pass. We excluded this packaging check from the experiment counts.

| Family | Equivalent control | Clearly wrong control |
|---|---|---|
| ARC-AGI-2 | JSON indentation | Change one color to a different valid integer |
| BIRD SQL | SQL whitespace | Return an empty result for a nonempty reference, or vice versa |
| DABstep and OfficeQA | Surrounding whitespace | Change the magnitude substantially, or use unrelated text for lists and strings |
| SpreadsheetBench | Change tab color | Insert unrelated text in a scored cell |

The [ARC specification](https://github.com/arcprize/ARC-AGI-2/blob/f3283f727488ad98fe575ea6a5ac981e4a188e49/readme.md#L44) describes integer grid values. Python row equality lets JSON booleans compare equal to 0 and 1. We left this as a schema review because the local instruction requests a two-dimensional JSON array. Spreadsheet edits test scored values. They say little about formula provenance or behavior on different inputs. The spreadsheet script permits conversion failures, so we checked the conversion messages and value differences. The tests provide evidence of recalculation attempts. Excel compatibility remains unverified.

Each task has one status. The totals are 14 explicit mismatches, 12 for review, 18 policy observations, 55 consistent with the tested expectation and 1 unchanged target. The [scorecard](scorecard.py) includes only 400 core checks plus 14 manually selected strict checks. It is a regression list derived from findings. **400/414 is not an accuracy estimate.**

## What was automated

- Code selected the task IDs, fetched and verified the files, prepared controls, isolated executions, read rewards, compared repeats and exported the evidence.
- We chose five families that support local CPU-only replay, wrote the adapters and reviewed instructions. We wrote two specific SQL transformations and chose the OfficeQA follow-up after examining its scoring logic. The harness does not discover arbitrary grader bugs autonomously.
- Each family had one byte-identical set of Python scoring files across its 20 sampled tasks. The shell scripts, inputs and labels can vary. Scaling to a new grader still requires specifying what must be preserved or rejected.
- We executed unmodified upstream `tests/test.sh` entrypoints directly in local Docker. This tests grading behavior on the saved final answer. Full agent sessions, task setup, retrieval corpora, reference correctness, live services and actual leaderboard scores were outside scope.

## Sources and sampling

We fixed the sample before scoring. We ranked task basenames by ascending SHA-256 of the UTF-8 string `reward-order-100-v1/<family>/<task>`. From the [Harbor dataset snapshot](https://github.com/harbor-framework/harbor-datasets/tree/37db108843a49bb31a592e37a75e2c40dc3f9749/datasets) we took the first 20 of 167 ARC tasks, 450 DABstep tasks, 246 OfficeQA tasks and 400 SpreadsheetBench Verified tasks in their respective folders. For [BIRD parity](https://github.com/harbor-framework/harbor/blob/3e5af0ba5fa57b180c8b1b088aac24e4f3501958/registry.json), we selected two small databases for offline evaluation and took the first 10 of 19 student_club tasks and 10 of 11 superhero tasks in those strata. [BIRD files](https://huggingface.co/datasets/harborframework/harbor-datasets/tree/82d1fb0c144d28b1fd9852006cee0a39e74bd4a8/datasets/bird-bench) are pinned separately.

All 160 sampled instruction and test files for [DABstep](https://hub.harborframework.com/orgs/adyen/datasets/dabstep) and [ARC](https://hub.harborframework.com/orgs/arcprize/datasets/arc-agi-2) matched [public Hub manifest hashes](hub_compare.json). This check covers 40 tasks. The other 60 claims apply to the linked snapshots. No claim of first discovery, current coverage of every Hub release or endorsement by any benchmark owner.

## Reproduce it

From a checkout of this repository, inspect the published observations with Python 3.10 or later. The optional gate returns exit code 1 when it finds a mismatch.

```sh
python3 audits/harbor-100/scorecard.py
python3 audits/harbor-100/scorecard.py --gate
```

To collect scores again, use a recent Git, curl 7.71+, Python 3.10+ and Docker. Review the pinned public scripts before running. Fetch and build require network access. The sample includes public evaluation answers. Keep downloads outside repositories and training data. The published records contain IDs, scores, hashes, observations and links only.

```sh
cd audits/harbor-100
scratch=$(mktemp -d)
python3 fetch.py "$scratch/sample"
docker build -t reward-order:calc-100 .
for i in 1 2
do
  python3 run.py "$scratch/sample" "$scratch/r$i" -j 3 || exit 1
  python3 followup.py "$scratch/sample" "$scratch/f$i" || exit 1
done
python3 analyze.py "$scratch/sample" "$scratch" "$scratch/report"
python3 scorecard.py "$scratch/report/results.json"
cmp "$scratch/report/results.json" ../../docs/harbor-100/results.json
```

To check just the Hub metadata, run `python3 hub_compare.py "$scratch/sample"`. The Hub API can change. For a smaller local run use `python3 run.py "$scratch/sample" "$scratch/subset" --family dabstep`. Full aggregation expects all tasks.

We ran a fresh offline container per task per pass. Five conditions shared that container, with the answer and reward reset between submissions. Task tests and the SQL database were mounted read-only. The original run used Linux arm64, Python 3.12.16, SQLite 3.46.1, LibreOffice 26.8.3.1 and openpyxl 3.1.5. The Dockerfile pins the Python image digest. Debian packages may change on rebuild. The spreadsheet image preinstalls LibreOffice and clears package sources to keep the test script offline. Reproduction checks 560 file hashes and requires matching pass records. The study contains no model-generated solutions or upstream fixes.
