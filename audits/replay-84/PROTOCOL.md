# Can a verifier fix change a real submission's grade?

The historical scores and example traces are known. This plan records the comparison before scoring the reconstructions. This is a retrospective case study of two public submissions.

## Population

Use all 14 scoring changes in [Snowflake #28](https://github.com/Snowflake-Labs/data-eng-bench/pull/28). Exclude the unrelated project selection change. The [Jitto Build](https://github.com/Snowflake-Labs/data-eng-bench/pull/10/files) and [data-agent](https://github.com/Snowflake-Labs/data-eng-bench/pull/20/files) submissions point to 16 public jobs. Each submission covers 103 tasks with three trials per task. Match exact Harbor v1.0.0 task digests, agent, agent revision and serving model. Retain all 84 selected trials, including failed or unrecoverable ones. Historical Hub rewards are 29/42 and 26/42, respectively. These are raw outcomes, independent of leaderboard promotion.

## Inputs and checks

1. Use the archived project if present. Otherwise reconstruct the authored project from recorded file operations. Record which mode was possible. Do not invent a solution, repair SQL, use the reference as an agent response, or ask a model to retry the task. Record limitations where file contents or working state are uncertain.
2. In disposable offline containers, run the originally published verifier and the same verifier with only the recorded scoring diff. Use the same reconstruction and pinned DuckDB base in both arms. Compare baseline reward and individual test outcomes against the archived verifier log. A matching score alone is insufficient.
3. Count a paired comparison only with a defensible reconstruction, matching historical reward and per-test outcomes, and two completed verifier runs free of execution errors. Count baseline disagreements, infrastructure errors and missing inputs separately. Keep any lower-confidence results visible. Matching tests cannot prove byte identity or semantic correctness.
4. Report changed decisions in each direction, newly failing assertions even on existing rejections, and breakdown by submission. Check any changed outcome on a second fresh pair and inspect it against the published instructions. A change caused by nondeterminism or setup is inconclusive. Any reconstruction or setup retries must be based on evidence from the source or execution, with the relevant limitation disclosed.
5. Report positive controls on deliberately edited reference answers separately. Report automatic retrieval, reconstruction and grading coverage separately from reviewed judgments. Do not interpret no observed changes as proof that a grader is correct, that a model never makes this mistake or that the patches are harmless outside this sample.

No remote grading requests, leaderboard updates or new agent inference are part of this comparison. Keep archives, solution files, signed URLs and raw tool logs out of the release.
