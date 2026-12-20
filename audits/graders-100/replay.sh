#!/bin/sh
# Run from this directory with a fresh output directory outside the checkout.
set -eu
d=${1:?Supply a new output directory}
mkdir "$d"
python3 fetch.py "$d/input"
python3 newer.py "$d/input" "$d/newer"
docker build -t reward-order:mutate .
python3 run.py "$d/input" "$d/pass1" -j 4
python3 recheck.py "$d/input" "$d/pass1" "$d/pass2"
python3 blank.py "$d/input" "$d/pass1" "$d/blank"
python3 verify_empty.py "$d/input" "$d/pass1" "$d/empty"
python3 numeric_followup.py "$d/input" "$d/pass1" "$d/gaps"
python3 numeric_followup.py "$d/input" "$d/pass1" "$d/gaps2"
python3 bounds.py "$d/input" "$d/pass1" "$d/bounds1"
python3 bounds.py "$d/input" "$d/pass1" "$d/bounds2"
python3 entry.py "$d/input" "$d/pass1" "$d/entry"
python3 explore.py "$d/input" "$d/newer" "$d/branch"
python3 explore.py "$d/input" "$d/newer" "$d/certify" --certify "$d/branch"
python3 report.py "$d" "$d/report"
python3 verify.py "$d/report/results.json"
