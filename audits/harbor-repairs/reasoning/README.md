# Reasoning Gym on Harbor

We selected one public [Harbor task per distinct Python scoring method](sample.json) from `reasoning-gym/reasoning-gym-easy`. Its 35 selected tasks have a shared launch script and 35 different `score_answer` implementations. The script dispatches through the dataset name. We compared the executable syntax trees after removing method docstrings and location metadata. The comparison covers function bodies, so edits to helpers can change scores without changing a method's fingerprint.

The sample uses the first example (seed 45, index 0) per eligible dataset. We selected the first 35 distinct task names in lexical order after filtering to the reviewed, directly named scoring modules with a nonempty string answer. We excluded dynamically executed code, symbolic expression evaluators, code generation and sensitive domains. This convenience sample cannot estimate a defect rate.

## Results

The [score record](results.json) is keyed by Harbor task ID. Each run contains the original reference, a whitespace control and shape-dependent changes. The reference and padded answer earned full credit on all 35 tasks for all four versions. Missing scores are JSON null. The runner removes the old reward file before every attempt.

| Version | Attempts | Rewards | Flagged graders |
| --- | ---: | ---: | ---: |
| PyPI 0.1.25 | 424 | 423 | 13 |
| [Upstream source](https://github.com/open-thought/reasoning-gym/tree/e6afae9dd186f1590addfc58262f6d8fad031ba6) | 424 | 423 | 12 |
| Upstream with two generated edits | 424 | 423 | 10 |
| Upstream with all six edits | 424 | 424 | 10 |

Each row reuses the same 424 inputs. The runner flags full credit for mutations, missing or invalid scores, and reduced credit for positive controls or a duration recomputed from timestamps. Some mutations preserve the answer, such as reversing a symmetric grid or reordering anagram groups. The audit agent reviewed the task instructions and scoring code to classify the flags in [results.py](results.py).

Six graders still had clear discrepancies in the upstream source. The word edits reduced five full-credit scores to partial credit, while one already partial score also decreased. Across all six edits, 13 altered answers lost full credit and a malformed grid that raised an exception now produced zero. Other accepted variations remain and the edits do not cover every possible malformed answer.

* [Word sorting and letter jumble](words.patch) ignored extra words when calculating partial credit. After reviewing that pattern we built [a narrow generator](repair_words.py) to find a matching position loop, guarded index and denominator, update both denominators and create both regression tests.
* [Fraction simplification](fraction.patch) accepted extra arithmetic following a correct LaTeX fraction. [GSM symbolic](gsm.patch) ignored a leading minus sign. [PR 603](https://github.com/open-thought/reasoning-gym/pull/603) edits the same parser for a different issue.
* [Game of Life](grid.patch) ignored extra rows or cells. Passing an object produced no reward due to a KeyError. [PR 588](https://github.com/open-thought/reasoning-gym/pull/588) touches the same method and also handles missing keys.
* [Time intervals](time.patch) accepted a fourth field and had a stored target one millisecond short. The [follow-up](time_check.py) checked 100 generated examples of the same type and found 43 answers a millisecond short. This group includes the Harbor question at index 3. All 100 matched after switching from floating-point truncation to integer milliseconds. The frozen task still requires regeneration. These examples add no graders to the sample.

The audit agent wrote the other four changes individually after reviewing the evidence. The opposite Boolean on Game of Life Halting passed in 0.1.25 and failed upstream, where [PR 561](https://github.com/open-thought/reasoning-gym/pull/561) already fixed the problem. Four flags were consistent with the intended criteria. Two remained inconclusive.

## Reproduction

Start in this directory with Python 3.10 or newer, Bash, curl, Git and Docker. The Docker build installs PyPI release 0.1.25. The Harbor Dockerfile leaves the version unpinned. [versions.txt](versions.txt) lists the observed package versions. The scripts run each original `tests/test_output.py` with `runpy` in an offline container, writing actual answer files and reading actual reward files. These are verifier runs with shared Python imports, without an agent or the Harbor orchestration layer. The method does not publish task answers.

```bash
python3 fetch_gym.py sample.json tasks
docker build -t reward-order:reasoning-gym .
git clone https://github.com/open-thought/reasoning-gym.git source
git -C source checkout --detach e6afae9dd186f1590addfc58262f6d8fad031ba6
git -C source worktree add --detach ../edited HEAD

bash run.sh release tasks > replay-release.json
bash run.sh main tasks source > replay-main.json
python3 repair_words.py edited replay-main.json
git -C edited diff | cmp - words.patch
bash run.sh words tasks edited > replay-words.json
git -C edited apply ../grid.patch ../gsm.patch ../time.patch ../fraction.patch
bash run.sh local tasks edited > replay-local.json
for v in release main words local ; do cmp "$v.json" "replay-$v.json" ; done

# The pre-patch run fails the six added tests. All 44 tests then pass.
bash checks.sh edited source
bash checks.sh edited
bash time_check.sh tasks source | cmp - time-before.json
bash time_check.sh tasks edited | cmp - time-after.json
python3 results.py
```

The [fetcher](fetch_gym.py) verifies the pinned dataset membership, all 350 file hashes in the 35 public task archives and the nine operational files per task recorded in the sample manifest. The patches are proposed source changes to [Reasoning Gym](https://github.com/open-thought/reasoning-gym) under its [Apache 2.0 license](Reasoning-Gym-LICENSE). See the [upstream notice](Reasoning-Gym-NOTICE.txt) for attribution.
