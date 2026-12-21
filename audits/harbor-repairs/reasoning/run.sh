#!/usr/bin/env bash
set -euo pipefail
# Usage: run.sh release /dir/tasks
#        run.sh main /dir/tasks /dir/reasoning-gym
#        run.sh patched /dir/tasks /dir/patched-reasoning-gym
mounts=()
if [ "$1" != release ]; then
  mounts+=(-v "$(cd "$3" && pwd):/source:ro" -e PYTHONPATH=/source)
fi
docker run --rm --network none --read-only --cap-drop ALL --security-opt=no-new-privileges --pids-limit 96 --cpus=1 --memory=1200m \
  --tmpfs /workspace --tmpfs /logs --tmpfs /tmp -e HOME=/tmp \
  -v "$(cd "$2" && pwd):/tasks:ro" -v "$PWD/probe.py:/audit/probe.py:ro" -v "$PWD/sample.json:/audit/sample.json:ro" \
  ${mounts[@]+"${mounts[@]}"} reward-order:reasoning-gym python /audit/probe.py "$1"
