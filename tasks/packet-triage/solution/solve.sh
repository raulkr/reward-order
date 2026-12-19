#!/bin/sh
set -eu
python3 - <<'PY'
from collections import defaultdict
import json
from pathlib import Path

by_comment = defaultdict(dict)
for e in json.loads(Path('/app/input/replies.json').read_text()):
    if e['state'] != 'draft':
        by_comment[e['packet'], e['round'], e['comment']][e['event']] = e

def decide(events, target):
    if not events:
        return 'request_reply'
    if len(events) > 1:
        return 'resolve_conflict'
    e, = events
    if e['state'] == 'withdrawn':
        return 'request_reply'
    if not e['text'].strip():
        return 'complete_reply'
    if any(e[k] != target[k] for k in ('sheet', 'revision')):
        return 'correct_reference'
    return 'accept_reply'

report = {}
for p in json.loads(Path('/app/input/register.json').read_text()):
    comments = {}
    for cid, target in p['comments'].items():
        rows = list(by_comment[p['packet'], p['round'], cid].values())
        version = max((e['version'] for e in rows), default=None)
        last = [e for e in rows if e['version'] == version]
        comments[cid] = dict(action=decide(last, target), events=sorted(e['event'] for e in last))
    actions = {c['action'] for c in comments.values()}
    route = 'ready' if actions == {'accept_reply'} else 'return'
    if 'resolve_conflict' in actions:
        route = 'escalate'
    report[p['packet']] = dict(route=route, comments=comments)
Path('/app/output/report.json').write_text(json.dumps(report, indent=2) + '\n')
PY
