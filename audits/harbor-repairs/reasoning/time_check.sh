#!/usr/bin/env bash
set -eu
docker run --rm --network none --read-only --cap-drop ALL --security-opt=no-new-privileges --pids-limit 96 --cpus=1 --memory=1200m \
  --tmpfs /tmp -e HOME=/tmp -v "$(cd "$1" && pwd):/tasks:ro" -v "$PWD/time_check.py:/audit/time_check.py:ro" \
  -v "$(cd "$2" && pwd):/source:ro" -e PYTHONPATH=/source reward-order:reasoning-gym python /audit/time_check.py
