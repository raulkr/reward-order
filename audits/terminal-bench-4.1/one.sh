#!/bin/sh
set -eu
task="$1"
case "$task" in
   legacy-utility-triage|heat-pump-warranty|cargo-flight-dispatch|photonic-waveguide-routing|intrastat-meldung) version=13;;
   fin-saccr-rwa|music-harmony|ontology-kg-querying|telecom-entity-resolution|sound-change-cascade) version=12;;
   *) exit 2;;
esac
source_dir="$(cd "$2" && pwd)"
probes="$(cd "$3" && pwd)"
docker run --rm --network none --memory=1800m --cpus=2 --pids-limit=180 \
  -v "$source_dir/tasks/$task:/src/tasks/$task:ro" -v "$probes/$task.py:/probe.py:ro" \
  -e TB_TASK="$task" "reward-order:tb41-py$version" \
  sh -ec 'cp -R "/src/tasks/$TB_TASK/tests" /tests; mkdir -p /app/output; exec python /probe.py'
