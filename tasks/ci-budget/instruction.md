# Select a release test plan

A build has one serial test runner. Use /app/release.json to select the suites that maximize the total weight of distinct risks covered within the time budget. Each risk counts only once even if several suites cover it.

Select every mandatory suite. Include all prerequisites listed in requires for each selected suite. Missing requires means no prerequisites. Include a suite at most once. Order is immaterial because the scheduler handles dependency order. Sum the minutes of all selected suites, including prerequisites and mandatory suites. The sum may equal the budget.

Write /app/output/report.json as a UTF-8 JSON array of selected suite names, at most 100,000 bytes. Use exact names and no other content. Any maximizing plan earns full credit. A feasible plan earns its covered weight divided by the maximum feasible covered weight. An invalid plan, a missing report or an over-budget plan earns zero.
