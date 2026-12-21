#!/usr/bin/env bash
set -eu
# Usage: checks.sh /checkout-with-new-tests [/checkout-with-original-code]
repo=$(cd "$1" && pwd)
source_dir=$(cd "${2:-$1}" && pwd)
docker run --rm --network none --read-only --cap-drop ALL --security-opt=no-new-privileges --pids-limit 96 --cpus=1 --memory=1400m \
  --tmpfs /tmp -e HOME=/tmp -v "$repo/tests:/tests:ro" -v "$source_dir/reasoning_gym:/src/reasoning_gym:ro" \
  -e PYTHONPATH=/src reward-order:reasoning-gym python -m pytest -q -p no:cacheprovider /tests/test_{letter_jumble,word_sorting,game_of_life,gsm_symbolic,time_intervals,fraction_simplification}.py
