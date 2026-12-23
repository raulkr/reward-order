# GitHub grader replay study

The cohort has 1,000 distinct real trials. We excluded the 84 earlier replay IDs and the 1,000 prior audit IDs. This is a retrospective study, with source changes known during selection. The 234 Snowflake IDs were fixed first. The saved roster predates the main hosted run. Preliminary reconstruction and adapter development were part of selection. An exact sample survives in roster.json. We chose benchmarks and tasks based on public provenance, availability of saved artifacts and available adapters. We did not select individual scores. Do not replace inaccessible archives or mismatches.

- 620 Terminal-Bench 4.0 attempts across 10 tasks with saved artifact contracts and unchanged instructions. Select 62 per task from leaderboard positions 1 through 32, retaining only exact task digests. Compare the v4.0.0 release files against v4.1.0.
- 234 Data Engineering Bench attempts on the 39 remaining tasks in submissions 10 and 20. Compare each published task digest with Snowflake's pinned master. Compare the full test directory, including fixtures, and account for the DuckDB backend.
- 84 Enterprise-Bench 2.0 attempts across 42 tasks from leaderboard positions 4–6 matching the GitHub revision before PR 182. Compare the new rubric with its parent. Do not substitute a different judge or estimate a score if the prescribed model cannot be used.
- 62 Terminal-Bench 2.1 attempts, one per selected programming or data task from leaderboard positions 1 and 6. Check for changes against the official GitHub repository.

Within each group retain finished, non-error, scored, non-oracle agent trials with a known start time and matching release digest. Sort attempts per task by SHA-256 of UTF-8 `upstream-1000-v1/` plus trial UUID. Take one per task per round, breaking ties by that same ordering, until the quota is met. For Snowflake use all eligible trials. No new model responses count.

## Denominators

Report exact version comparisons, source changes, replay attempts and matched pairs separately. Unchanged graders are controls. A file diff alone cannot establish an effect. A comparable pair requires an identified archive and output, the old verifier reproducing the archived binary score, and a completed new grade on the same input. Missing outputs, execution gaps, ambiguous binary grades or disagreement with the baseline must be reported separately. Preserve genuine historical grader failures if the same failure is reproduced with evidence in the original and fixed by the upstream change. Do not attribute an unrelated local setup error to an agent.

Measure changed scores in each direction. No extrapolation to any full leaderboard, no automatic correctness labels and no official submission changes. Publish only code, hashes, public identifiers and aggregate or minimal per-trial outcomes. Keep raw answers, logs, workbooks and signed artifact locations private.
