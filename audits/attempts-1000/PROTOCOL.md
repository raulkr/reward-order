# Decision audit · scope fixed before screening

The unit is a completed public Harbor agent trial with a recorded binary reward. The roster freezes 1,000 trial IDs. No new model runs, reference solutions or synthetic submissions count. This is a purposive search for errors. It cannot estimate a leaderboard-wide error rate.

| Source | Task names | Attempts per task | Selection |
|---|---:|---:|---|
| Enterprise-Bench L1/L2 2.0 | 40 | 10 | Four and three from two ComputerRunTask rows plus three from Codex. All names with that coverage. |
| Snowflake Data Engineering Bench | 50 | 6 | Three each from submissions 10 and 20. Exclude all 14 tasks in the previous replay, take the first 50 of 89 by hash. |
| Terminal-Bench 4.1 | 15 | 8 | Four per leaderboard row, including eight names from our earlier diagnostic study. |
| Terminal-Bench 2.1 | 15 | 8 | Four per row, selected data, programming and numerical work. |
| Vetto Terminal Tasks Open | 10 | 6 | Three per row, selected applied and data work. |

For the last three groups we chose task names explicitly. The roster lists exact rows, jobs and task digests. One Enterprise task name, eng-l1-c, spans multiple digests. Only compare within a digest. During discovery we viewed metadata including some scores and inspected sample formats. Exclude first-trial probes and metadata lookup IDs, unfinished runs, reported execution errors and missing or nonbinary rewards. Within each source and name, order eligible trials by ascending SHA-256 of UTF-8 `reward-order-1000-v1/` plus trial UUID. Use the same rule for the 50 Snowflake task names. No replacement for missing archives, incomplete evidence or inconvenient outcomes.

## Evidence threshold

* Verify identity and rewards against archive records. Screen available evidence for inconsistent score records, test failures versus rewards, repeated rejection reasons and mixed judge decisions for identical or comparable work. Grouping is triage only. Additional task-specific checks are exploratory and must be identified as such.
* Count a wrong decision once per trial only if the stated criteria and saved work directly establish a wrong pass or rejection. For a rejection, ruling out one reason is insufficient if another disqualifying defect remains. For a pass, a single demonstrated violation of a mandatory criterion suffices. Require a second review for counted findings. Distinguish a code-verifiable contradiction from interpretive adjudication.
* Unresolved intent, fragile tests, disagreement without sufficient evidence, setup failures and replay gaps stay separate. A consistent test or unflagged trial is not certified correct. Report manual or model-assisted review separately from deterministic automation. Report attempts, distinct tasks and shared causes separately.
* Only publish minimal metadata, summary evidence, checks and hashes. Never publish archives, private URLs, agent transcripts or answer keys. No changes to official scores.
