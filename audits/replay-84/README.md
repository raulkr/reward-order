# Did 14 grader fixes change any agent scores?

[Interactive report](https://raulkr.github.io/reward-order/replay-84/) · [CSV](../../docs/replay-84/results.csv) · [JSON](../../docs/replay-84/results.json) · [Plan recorded before replay](https://github.com/raulkr/reward-order/blob/40d1233/audits/replay-84/PROTOCOL.md) · [GitHub run](https://github.com/raulkr/reward-order/actions/runs/50772176030)

**None of 83 comparable scores changed.** We reconstructed 84 public Data Engineering Bench attempts from their recorded file operations. The original grader reproduced all 84 archived binary scores. It reproduced the exact outcomes of every named test on 83 attempts. One archived run failed during setup and stays outside the comparison.

| Submission | Archived passes | Comparable original | Patched | Lost credit | Gained credit |
|---|---:|---:|---:|---:|---:|
| [Jitto Build · Claude Opus 5.5](https://github.com/Snowflake-Labs/data-eng-bench/pull/10) | 29/42 | 29/41 | 29/41 | 0 | 0 |
| [data-agent · DeepSeek Flash](https://github.com/Snowflake-Labs/data-eng-bench/pull/20) | 26/42 | 26/42 | 26/42 | 0 | 0 |
| Total | 55/84 | 55/83 | 55/83 | 0 | 0 |

The 55 passing submissions span 10 tasks. Only those had credit to lose. On customer acquisition, lifetime value forecasting, inventory turnover and order intervals, every comparable submission already failed. These four tasks account for 23 of the 28 comparable failures.

We found no new failing test, changed failure location or changed recorded scoring component on any comparable submission. Seven patches introduced a standalone test. All 41 extra cases in comparable runs passed, including 24 on attempts that failed other tests. The other seven patches put assertions inside existing checks. An earlier failure can prevent an assertion from running. The six paid search attempts retained one skipped test apiece. We did not instrument branch coverage.

## What ran automatically

1. [Select](select_trials.py) two submissions, each with 309 attempts across 103 tasks. The [16 public jobs](submissions.json) identify the agents, versions, serving models and effort settings. Take every trial for the 14 scoring patches in [Snowflake #28](https://github.com/Snowflake-Labs/data-eng-bench/pull/28), requiring an exact task digest. This gives three per agent per task. [Freeze the 84 IDs](roster.json) before replay. The scores were known, so this is a retrospective comparison. The team chose the two submissions and the patches.
2. [Download the public archives](archives.py). None had a usable workspace snapshot. In 42 cases the artifacts were absent, and 42 contained an empty manifest. Pin the [archives, trajectories and test logs](archives.json). Reject unexpected files or mismatched hashes.
3. [Restore the project files](hosted.py). We implemented two adapters. [data-agent](data_agent.py) used 497 successful file operations to recover 347 files on 42 trials. Recorded readbacks provided additional checks on eight of them. [Jitto Build](jitto.py) yielded 371 files from 433 operations on 42 trials. Sixteen were literal edits and writes. The other 26 used reviewed, hash-locked edit sequences in isolated containers. The adapter interprets recorded commands and omits exploratory work, full shell state, generated build files and the unused backend. It cannot establish that every recorded edit persisted. All 84 [project hashes](overlays.json) were distinct and matched the local reconstruction.
4. [Prepare each scoring change](prepare.py) using the published Harbor v1.0.0 tests. Require the single scoring hunk to match exactly once in both the published and pinned upstream versions. The earlier [repair study](../harbor-repairs/data/) identified drift between them. Apply only the scoring hunk to the archived version. [Provenance](provenance.json) records the file and patch hashes. The separate price elasticity project-selection change is out of scope.
5. [Grade twice](grade.py) in separate network-isolated Linux ARM64 containers with the same recovered files, pinned DuckDB image and original test launcher. The [offline setup](inside.py) uses installed packages and suppresses network dependency resolution. One standalone HR project needed the image's matching dbt_utils 1.3.3 dependency. Sales velocity and workforce analytics read existing tables before rebuilding, so we materialized the relevant submitted models before each grade. No agent solution was corrected and no new model inference was used.
6. Compare each archived test name and status against the original replay, including skips, failures and errors. Compare the original and patched rewards and newly failed tests. [Map traceback lines](components.py) back to the original sources and compare failure locations, exception types and component categories. This helps detect failures inside one aggregate test. [Generate the report](report.py) from the workflow observations. The [14 parallel jobs](../../.github/workflows/replay-84.yml) finished in under nine minutes including setup. That time excludes developing adapters, reviewing edits, the additional runs and analysis.

We also repeated 33 pairs locally, covering both submissions on every task. We kept 19 trials already started locally, added the first trial by ID for uncovered agent/task combinations and included the setup error. All 33 matched the hosted test outcomes, scores and recorded failure sites. These are duplicates for reproducibility and do not increase the sample.

## Why a zero can mislead

[Trial d794925c](https://raulkr.github.io/reward-order/replay-84/#t-d794925c-8ef4-465d-860b-b8a9b929f338) had five setup errors in the archive. Both primary replays ran to completion and failed reconciliation. All three rewards were zero.

The agent had set a profile directory outside the project files. We checked the recorded setting and readback, then [restored that one variable](profile_diagnostic.py) in two fresh containers. The [diagnostic](../../docs/replay-84/profile.json) reproduced the exact five archived setup errors. All six tests in the patched run also hit the missing profile, including the added test. The submission remains excluded under the original protocol. A file snapshot alone may omit environment state needed for replay.

## Separate controls

The [control records](../../docs/replay-84/controls.json) compare 14 known bad examples from the earlier repair study with fresh runs on the patched Hub graders. Twelve use the published reference solution and two use the previously corrected upstream scripts for order intervals and inventory turnover. On each task the original grader gave credit to both the clean and edited example. All clean examples still passed, and every edited example scored zero on the patched grader. The edits collapse an ID column, repeat one key, or duplicate a row. A deliberate example measures whether a check can detect that defect. It says nothing about how often an agent makes it.

On 13 of 14 only the expected check failed. The stockout control used an unordered row selection. A consistency check failed too, so it remains a failed isolation check in the published data. In a [separate repeat](../../docs/replay-84/ordered-duplicate.json), we sorted before choosing the duplicate. Both graders passed the 2,102-row reference. The original accepted the 2,103-row edit and the patched version failed only the intended check.

For example, [customer risk](https://raulkr.github.io/reward-order/replay-84/#risk) gave full credit after all 1,035 customer IDs were changed to the same ID. The new check rejected that case. All six real attempts passed both graders.

## Limits

These are raw binary rewards on two selected submissions, with six clustered attempts per task. The replay does not label the answers independently or measure a change in evaluation accuracy, leaderboard rank or training outcomes. A matching test vector is evidence for reconstruction fidelity, never proof of byte identity. Zero observed changes cannot rule out rare mistakes or regressions on unseen answers. No remote grades were submitted. A useful follow-up would preserve complete final state and independently review a sample of unchanged passes and failures against the instructions.

## Verify or rerun

From the repository root, Python 3.12 can check internal consistency of the release offline. The second command also compares the study to the original GitHub artifacts while they remain available. The workflow keeps the artifacts for 14 days. The release retains the per-trial summaries.

```sh
python3 audits/replay-84/verify.py
gh run download 50772176030 -R raulkr/reward-order --dir runs
python3 audits/replay-84/verify.py --hosted runs
```

To run the study from public archives, use a fresh private working directory, Docker on Linux ARM64 or compatible emulation, and the pinned inputs. The workflow runs each task on a separate disposable runner. Use isolated infrastructure for untrusted project files. The adapters support these reviewed traces. Extending them to a different submission requires review. Archive access depends on the original host.

```sh
umask 077
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install httpx==0.28.1
docker pull ghcr.io/snowflake-labs/data-eng-bench-base@sha256:44ba3dcf5690da2752aa8c0874ffe4c73b124ca0b61b8979b93fe2eb4643b5ca
python3 audits/replay-84/select_trials.py
work=$(mktemp -d)
for i in $(seq 0 13); do
  python3 audits/replay-84/hosted.py "$work/task-$i" "$i" || break
done
python3 audits/replay-84/profile_diagnostic.py "$work/task-2/hub" "$work/task-2" "$work/profile"
python3 audits/replay-84/report.py "$work" docs/replay-84/controls.json "$work/report" \
  --ordered docs/replay-84/ordered-duplicate.json --profile "$work/profile/profile.json"
```

For a quick test use only index 3 for the six customer risk attempts. Each index requires a new destination. Inspect the new report's summary before making claims. Wall times vary. The static page describes this release and requires the separately repeated local pairs.

To rerun the controls, follow the [dataset download and source checkout instructions](../harbor-repairs/data/#replay). Set HUB and SOURCE to the resulting data-eng-bench and source/tasks directories. The primary control script intentionally exits nonzero when an edit also fails another test. Inspect its evidence before interpreting a failure.

```sh
python3 audits/replay-84/prepare.py "$HUB" "$SOURCE" "$work/patched"
python3 audits/replay-84/controls.py "$HUB" "$SOURCE" "$work/patched" "$work/controls"
python3 audits/replay-84/ordered_duplicate.py "$HUB" "$work/patched" "$work/ordered"
```

Keep work directories private. The release omits raw commands, signed links, solution files and logs. It includes the public job and trial IDs, per-test status hashes, failed test names, scoring diffs and aggregate evidence.
