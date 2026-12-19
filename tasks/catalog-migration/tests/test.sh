#!/bin/sh
set -eu
mkdir -p /logs/verifier
if python3 -I "$(dirname "$0")/check.py"; then
    echo 1 > /logs/verifier/reward.txt
else
    code=$?
    if [ "$code" -ne 42 ]; then exit "$code"; fi
    echo 0 > /logs/verifier/reward.txt
fi
