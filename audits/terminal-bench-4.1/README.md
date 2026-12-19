# Ten Terminal-Bench 4.1 graders under test

[Read the interactive report](https://raulkr.github.io/reward-order/) · [Download the observations](results.json) · [Pinned benchmark](https://github.com/harbor-framework/terminal-bench/tree/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440) · [Release](https://github.com/raulkr/reward-order/releases/tag/v0.2.0)

**19 December 2026.** The same compressed music score passed, failed and passed again as its internal file was renamed. We used this kind of comparison to check ten task graders. Six probes ran the complete upstream grading script on prepared artifacts. Four exercised individual grading rules. Each test has a comparison case.

| Task | Test scope | What changed |
|---|---|---|
| Music harmony | Full grader | Renaming the internal score file changed the reward from 1 to 0 to 1. |
| Financial workbook | Full grader | Renaming tabs changed the reward from 1 to 0 to 1. |
| Cargo dispatch | Full grader | Four incorrect per-leg loads still passed 40 checks. An incorrect overall total failed. |
| Photonic routing | Full grader and geometry helpers | The grader rejected equality at the stated clearance limit. |
| Utility billing | Numeric comparison | The same decimal increment was accepted for 13 of 16 fields. |
| Filing archives | Metadata rule | A non-date satisfied the timestamp check. |
| Knowledge graph | Vocabulary rule | An unsupported predicate passed on an anonymous subject only. |
| Warranty payments | Amount comparison | Exact values passed. Increases of one cent failed. |
| Sound changes | Full grader | Behaviorally identical outputs tied as intended. |
| Customer matching | Full grader | Relabeling and reordering groups preserved full credit. |

**Four full-grader results differed from our reading of the requirements.** Three acceptable variants lost credit and one stale output retained full credit. Three additional discrepancies arose in individual functions. We found no discrepancy in the tested properties of the other three tasks.

**Scope matters.** These are targeted checks of the v4.1.0 Git release. They do not measure the prevalence of grading errors, establish how many leaderboard submissions changed, or estimate model performance. Where a requirement is implicit, the notes explain the interpretation. A clean check only applies to the tested property.

## Evidence by task


### 01 · MusicXML annotations

**Filename changed the grade** · Full grader · `music-harmony`

The same score passed as Chorale.musicxml, failed as Metamorphosis.musicxml and passed again as Variation.musicxml. Each archive had the same outer name and byte-identical score content. The first rootfile entry in the manifest pointed to the correct member each time.

The annotation reader excludes any member whose name contains META, even in the middle of an ordinary word. It read zero of 31 annotations in the second archive. Three of 13 criteria failed. The task specifies the outer file and label structure, with no internal naming restriction.

**Suggested change** &nbsp; Read the manifest's first rootfile instead of filtering filenames by substrings.

[instruction.md · L2-L4](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/music-harmony/instruction.md#L2-L4) · [verify_harmony.py · L222-L238](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/music-harmony/tests/verify_harmony.py#L222-L238) · [checks.py · L23-L37](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/music-harmony/tests/checks.py#L23-L37) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/music-harmony.py)

### 02 · Financial workbook

**Sheet titles changed the grade** · Full grader · `fin-saccr-rwa`

A reference workbook passed. Replacing underscores in both tab names with spaces caused four of 24 checks to fail. Restoring the names restored full credit. The CSV, populated cell coordinates, values, data types and formulas were unchanged. Each sheet still named its counterparty in A1. No formulas referenced other sheets.

The prompt requests one sheet per netting set. The grader searches tab names for literal identifiers. Four failed checks stem from this one lookup. As a negative control, a 2% change to one CSV amount also failed, as intended. This test concerns file interpretation only.

**Suggested change** &nbsp; Use an unambiguous in-sheet ID or document exact tab naming.

[instruction.md · L28](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/fin-saccr-rwa/instruction.md#L28) · [checks.py · L149-L153](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/fin-saccr-rwa/tests/checks.py#L149-L153) · [checks.py · L498-L507](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/fin-saccr-rwa/tests/checks.py#L498-L507) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/fin-saccr-rwa.py)

### 03 · Cargo dispatch

**Stale per-leg totals passed** · Full grader · `cargo-flight-dispatch`

The reference planner passed. A version that repeated the starting cargo on every leg also passed all 40 tests. Summing the undelivered manifest items before each leg showed that four of five reported loads were wrong. A one-unit error in the overall cargo total failed one check and reduced reward to zero.

The test changes a reported field after planning. It shows a gap in report verification. It does not establish a route, weight calculation or real-world safety failure. The requirement follows from the task asking for a correct plan and the meaning of this field in the supplied code.

**Suggested change** &nbsp; Reconcile each reported leg with prior deliveries, independently from the summary.

[instruction.md · L18-L20](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/cargo-flight-dispatch/instruction.md#L18-L20) · [dispatch.py · L158-L195](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/cargo-flight-dispatch/environment/dispatch.py#L158-L195) · [test_outputs.py · L448-L451](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/cargo-flight-dispatch/tests/test_outputs.py#L448-L451) · [verify.py · L177-L185](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/cargo-flight-dispatch/tests/verify.py#L177-L185) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/cargo-flight-dispatch.py)

### 04 · Photonic routing

**Minimum clearance rejected** · Full grader · `photonic-waveguide-routing`

The reference layout passed. Moving one straight run by 1 µm reduced its centerline clearance from 8 µm to exactly the allowed minimum of 7 µm. The full grader changed from 1 to 0. The only reported geometry error was clearance. The optimality check also failed because it requires valid geometry. On isolated sections the helper rejected 6 and 7 µm and accepted 8 µm.

Separately, a geometry helper rejected S-bend offsets of 0.05 and 99.95 µm with the prescribed forward span. It accepted 50 and rejected 100. This suggests an undocumented 0.1 µm guard band inside the stated open interval. Those offsets were tested on sections only.

**Suggested change** &nbsp; Use inclusive distance semantics at the threshold and clarify the S-bend tolerance.

[layout_spec.json · L15-L18](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/photonic-waveguide-routing/environment/layout_spec.json#L15-L18) · [README.md · L46](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/photonic-waveguide-routing/README.md#L46) · [verifier_check_routing.py · L543-L559](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/photonic-waveguide-routing/tests/verifier_check_routing.py#L543-L559) · [verifier_check_routing.py · L159-L167](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/photonic-waveguide-routing/tests/verifier_check_routing.py#L159-L167) · [instruction.md · L16](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/photonic-waveguide-routing/instruction.md#L16) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/photonic-waveguide-routing.py)

### 05 · Utility billing

**Tolerance depends on the value** · Individual check · `legacy-utility-triage`

All 16 numeric fixture fields matched at the expected value and all failed at +0.02. Adding exactly 0.01 in decimal passed for 13 fields and failed for three. In a synthetic check, 1.00 to 1.01 failed while 2.00 to 2.01 passed.

The documented tolerance is 0.01. Subtraction on binary floating-point values can put one exact decimal step just above the limit. This exercised the numeric comparator only. No workstation actions or signed logs were created.

**Suggested change** &nbsp; Compare exact decimal values at the specified resolution.

[README.md · L50](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/legacy-utility-triage/README.md#L50) · [test_scoring.py · L59-L69](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/legacy-utility-triage/tests/test_scoring.py#L59-L69) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/legacy-utility-triage.py)

### 06 · Filing archives

**Non-date accepted** · Individual check · `intrastat-meldung`

With identical synthetic XML, a matching confirmation and fixed metadata, a valid timestamp passed and an empty timestamp failed. The text “yesterday” also passed. An ISO timestamp one hour later than the simulated filing time passed too.

The archive policy requires the portal filing timestamp. The helper checks for a nonempty value and receives no trusted time. The non-date alone establishes the format gap. The one-hour comparison is illustrative. No live filing or complete workflow was performed.

**Suggested change** &nbsp; Provide the source time to the checker and compare parsed instants.

[04-archive-policy.md · L20-L25](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/intrastat-meldung/environment/shared/sop/04-archive-policy.md#L20-L25) · [rules.py · L399-L434](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/intrastat-meldung/tests/rules.py#L399-L434) · [checks.py · L137-L149](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/intrastat-meldung/tests/checks.py#L137-L149) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/intrastat-meldung.py)

### 07 · Knowledge graph

**Vocabulary check skipped** · Individual check · `ontology-kg-querying`

One synthetic statement was added to the supplied visible graph. An unsupported predicate failed when the subject had a name but passed when the subject was an anonymous RDF node. Both versions using a known predicate passed the vocabulary test. All four preserved the source graph.

The rule skips a triple when either endpoint is an anonymous node. The prompt restricts the vocabulary of every added statement. These controls isolate vocabulary validation. They do not test whether the statement is necessary or supported by the source data.

**Suggested change** &nbsp; Distinguish preexisting blank nodes from newly added statements and validate vocabulary on all additions.

[instruction.md · L14](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/ontology-kg-querying/instruction.md#L14) · [test_outputs.py · L294-L317](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/ontology-kg-querying/tests/test_outputs.py#L294-L317) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/ontology-kg-querying.py)

### 08 · Warranty payments

**Amounts matched consistently** · Individual check · `heat-pump-warranty`

Across 40 amount fields with seven distinct values, both two-decimal text and numeric representations passed. Adding one cent failed in all 40 cases. All nonfinite controls failed too.

This checks only the comparison of covered amounts. Portal submission, claim eligibility and evidence handling remain untested.

[test_scoring.py · L60-L80](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/heat-pump-warranty/tests/test_scoring.py#L60-L80) · [test_scoring.py · L100-L105](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/heat-pump-warranty/tests/test_scoring.py#L100-L105) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/heat-pump-warranty.py)

### 09 · Sound changes

**Equivalent outputs tied** · Full grader · `sound-change-cascade`

Reversing rule storage while retaining the explicit application order preserved the passing grade. A partial cascade matched just 2 of 780 training pairs and none of 168 held-out pairs. It scored zero. Omitting the final rule still matched all 948 pairs and passed.

The documentation explicitly grades output equivalence and awards no partial credit. An apparently redundant rule on this fixture is insufficient evidence of a defect. Equivalence on unseen words remains unknown.

[README.md · L45-L48](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/sound-change-cascade/README.md#L45-L48) · [reward.toml · L3-L7](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/sound-change-cascade/tests/reward.toml#L3-L7) · [checks.py · L167-L214](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/sound-change-cascade/tests/checks.py#L167-L214) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/sound-change-cascade.py)

### 10 · Customer matching

**Cluster identities were immaterial** · Full grader · `telecom-entity-resolution`

The reference grouping and a version with reversed group order, reversed records and reassigned labels both passed all ten criteria. Splitting every record into a singleton failed the six global and stress-subset metric checks.

The grader uses record pairs, so relabeling should preserve its result. This checks the intended invariance and a large negative control. It does not test every near-threshold grouping.

[instruction.md · L23-L28](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/telecom-entity-resolution/instruction.md#L23-L28) · [checks.py · L47-L73](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/telecom-entity-resolution/tests/checks.py#L47-L73) · [checks.py · L224-L281](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/telecom-entity-resolution/tests/checks.py#L224-L281) · [Probe ↗](https://github.com/raulkr/reward-order/blob/v0.2.0/audits/terminal-bench-4.1/probes/telecom-entity-resolution.py)

## Inspect the scores without Docker

Run `python3 scorecard.py` in this directory. The [Reward Order checker](../../reward_order.py) compares 19 observed full-grader rewards against the acceptance judgments in [scorecard.py](scorecard.py). Review the disagreements in [scorecard.json](scorecard.json). These judgments are ours, and the full numerical observations remain available separately. The four function-only probes have no measured task reward and are excluded from this comparison.

## Reproduce

Docker, a POSIX shell, Git and Python 3.10+ are required. The following command fetches only the selected task directories, checks the pinned revision and builds the two local images before testing. The initial build and source fetch require network access. Each probe itself runs in a fresh Docker container with networking disabled, a read-only upstream task mount and a disposable working directory.

```sh
git clone --branch v0.2.0 --depth 1 https://github.com/raulkr/reward-order.git
cd reward-order/audits/terminal-bench-4.1
python3 reproduce.py -j 2 --out /tmp/tb41-rerun.json
```

For a single task, append its exact name from [tasks.txt](tasks.txt). The runner accepts a clean local checkout via `--source PATH` and existing probe images via `--no-build`. It compares observations with [results.json](results.json) and returns zero when it reproduces them, including any surprising behavior. Differences and execution errors return nonzero. After a complete rerun, pass its file to `python3 scorecard.py --rerun /tmp/tb41-rerun.json`. The photonic example is compute-intensive. Budget several minutes. Avoid running unreviewed third-party tasks on a sensitive host.

## What was measured

- The ten tasks were chosen for CPU feasibility, variety and the ability to check file formats or numerical rules before running the probes. This is a purposive sample. All ten appear in the [release manifest](https://github.com/harbor-framework/terminal-bench/blob/4070d6cef56a7d20cb5dc98d5e10ada88a6b9440/tasks/dataset.toml).
- The unit of analysis is one task. Several failed criteria may share a single cause. The six complete checks invoked the unmodified upstream `tests/test.sh` script on prepared inputs, including local derivatives of the project's reference artifacts. Four probes called only specific upstream criteria or functions. No model trials, live portals, official Harbor jobs or leaderboard submissions were involved.
- Nine probes were repeated with the same recorded observations. The first routing wrapper interpreted the grader's normal rejection exit code as a process failure. We corrected the wrapper to require consistency between exit status and reward, reran both layouts in separate containers and combined their results. The published probe runs the same two cases sequentially. Both recorded rewards agree with the grading scripts' outputs from the earlier run.
- The probe images use CPython 3.12 or 3.13 on Linux ARM64, with Python dependencies frozen for this experiment. They share base images across tasks. Production verifier images and per-task dependency lockfiles can differ. The test code stays unchanged. Input construction, local package lists and observations are public. No reference answer files or raw customer records are included.
- The [MusicXML packaging guide](https://www.w3.org/2021/06/musicxml40/tutorial/compressed-mxl-files/) describes the archive manifest. The test updates the rootfile entry along with each name and verifies the linked file bytes.
- A source comparison against [development commit bcbb24f](https://github.com/harbor-framework/terminal-bench/tree/bcbb24f5f9ce513c06bd7a1c76e056dd08e4e5b6) found five task directories unchanged. Music harmony had changed task text or metadata with an identical tests directory. Four paths were absent there, including the workbook and routing tasks. The observations apply only to the pinned release. We did not test development versions or infer why any path changed.
- This is an independent study. No endorsement, novelty, exploitation or leaderboard impact is claimed. [Terminal-Bench's own regrade notes](https://www.tbench.ai/news/terminal-bench-4-1) provide context on the team's earlier verifier improvements.
