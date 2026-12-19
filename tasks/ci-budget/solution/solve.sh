#!/bin/sh
set -eu
python3 - <<'PY'
import itertools, json
from pathlib import Path
cfg = json.loads(Path('/app/release.json').read_text())
s = cfg['suites']
best = -1
for k in range(len(s)+1):
    for plan in itertools.combinations(s, k):
        if not set(cfg['mandatory']).issubset(plan):
            continue
        if sum(s[n]['minutes'] for n in plan) > cfg['minutes']:
            continue
        if any(r not in plan for n in plan for r in s[n].get('requires', [])):
            continue
        value = sum(cfg['weights'][r] for r in {r for n in plan for r in s[n]['covers']})
        if value > best:
            best, answer = value, plan
Path('/app/output/report.json').write_text(json.dumps(answer))
PY
