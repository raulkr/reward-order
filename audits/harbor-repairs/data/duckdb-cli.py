"""Run the input SQL for tasks whose solution uses a DuckDB CLI heredoc."""

import sys

import duckdb

if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
    raise SystemExit("This adapter accepts a database filename and SQL on stdin only.")
with duckdb.connect(sys.argv[1]) as conn:
    conn.execute(sys.stdin.read())
