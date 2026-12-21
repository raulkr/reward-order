# Holdout protocol

This file and [the roster](plan.json) are committed before scoring. The baseline is [v0.5.0](https://github.com/raulkr/reward-order/tree/91172da3c739b1c22bdbd244ee892410d4deeff0). Keep its selection fingerprints, mutation definitions, controls, automatic flags and patch generators byte-for-byte unchanged. This holdout tests transfer to unseen tasks, including a new Python submission layout. It is a convenience sample.

## Sample

1. Take the remaining 17 distinct eligible tasks from the previous 82-task Data Engineering Bench pool in order. Use the original DuckDB container and scripts with automatic edit choice.
2. Take the six remaining eligible direct Reasoning Gym scoring methods from the same pinned Easy inventory and source versions. Replay both the release and pinned upstream code.
3. Take all eight unused eligible BigCodeBench Hard Complete suites. Add 69 TaskTrove UnitSyn Python v3 suites. Rank candidates by SHA-256 of `reward-order-holdout-v1/` followed by the Harbor task name. Consider the first 155 UnitSyn candidates in that order. Apply the previous instruction exclusion list, require a Python reference with a function or class, and check imports against the existing dependency lists plus the task’s own solution module. Skip dynamic execution. Use the existing Python test-body fingerprint and exclude repeated fingerprints. Only the adapter maps filenames and paths. The task tests and reference Python text stay unchanged.
4. Exclude all 310 previous task IDs and previously selected fingerprints. Do not replace a task that fails to run, has a failing control or yields no finding.

## Measurement

Record all 100 outcomes. Keep invalid controls, missing rewards, unsupported changes and failures separate. A Python flag requires an observed change with a full score. Repeat the original controls and flagged operations under the published recheck rule. Keep the original Reasoning Gym flag logic, including whitespace controls. For dbt report whether the changed table was materialized and whether full credit persisted. Check the prompt and implementation before calling an automated flag a defect. Keep unresolved alerts visible.

Use only the two existing generators, for dbt key checks and Reasoning Gym word scoring. There is no general Python-suite repair generator in this release. Run the original and proposed check on the same reference and altered output. Count a fix only if a passing reference stays at full credit and at least one demonstrated wrong answer loses full credit. No hand-written fixes or new task-specific probes in this evaluation. Publish the full-sample counts, the count eligible for automatic repair, candidate yield and verified repairs. Report results at the task level. A clean trial cannot establish correctness or measure recall.
