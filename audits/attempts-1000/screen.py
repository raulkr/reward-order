"""Recompute per-trial evidence and triage. Read only, with no extraction or evaluation of archive code."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import tarfile

HERE = Path(__file__).resolve().parent
ROSTER = json.loads((HERE/'roster.json').read_text())
HUB = json.loads((HERE/'hub.json').read_text())


def read(tf, name, limit=32 << 20):
    files = [m for m in tf.getmembers() if m.name == name]
    if len(files) != 1 or not files[0].isfile() or files[0].size > limit:
        raise ValueError(f'Invalid member {name}')
    return tf.extractfile(files[0]).read()


def numbers(text):
    return {int(v.replace(',', '')) for v in re.findall(r'(?<!\w)\d+(?:,\d{3})*(?!\w)', text) if len(v)<20}


def exact_counts(j):
    marker = 'must be satisfied for PASS):**'
    if marker not in j['system_prompt']:
        return None
    rules = j['system_prompt'].split(marker, 1)[1].split('**Weighted Criteria')[0].split('**About Weighted Criteria')[0]
    expected = set()
    for line in rules.splitlines():
        line = re.sub(r'^\s*\d+\.\s*', '', line)
        if '(exact count)' in line:
            nums = numbers(line.split('(exact count)')[0])
            if len(nums) == 1:
                expected.update(nums)
        elif 'matching exactly.' in line:
            expected.update(numbers(line.split('matching exactly.')[1]))
    if expected:
        return int(expected <= numbers(j['agent_response']))


def tables(answer):
    """Extract simple Markdown tables with header separators. Skip ragged tables."""
    for block in re.findall(r'(?:^\|[^\n]*\|[ \t]*(?:\n|$)){3,}', answer, re.M):
        cells = [[v.strip(' *') for v in line.strip()[1:-1].split('|')] for line in block.splitlines()]
        if len({len(row) for row in cells}) == 1 and all(re.fullmatch(':?-+:?', v) for v in cells[1]):
            yield cells[2:]


def sum_signal(j):
    # Exploratory. Look for a column of counts that reconciles to a required total
    # when combined with the number of rows in a different table.
    required = j['system_prompt'].split('**Required Criteria (ALL')[-1].split('**About Weighted')[0]
    totals = numbers(required) & numbers(j['agent_response'])
    ts = list(tables(j['agent_response']))
    for k, t in enumerate(ts):
        for col in zip(*t):
            if not all(re.fullmatch(r'\d{1,7}', v) for v in col):
                continue
            subtotal = sum(map(int, col))
            for l, other in enumerate(ts):
                if l != k and subtotal+len(other) in totals and subtotal > 10:
                    return True
    return False


def judge(j):
    reason = j['explanation']
    section = re.split(r'(?im)^\W*Weighted Criteria\s*:', reason)[0]
    marks = re.findall(r'(?i)Criterion\s*(\d+)\s*\[(Pass|Fail)\]', section)
    failed = sorted('C'+k for k, mark in marks if mark.lower() == 'fail')
    flags = []
    numeric = exact_counts(j)
    if numeric is not None and numeric != j['score']:
        flags.append('number-mismatch')
    if not j['score']:
        if sum_signal(j):
            flags.append('table-total')
        if (re.search(r"\b(?:exclud\w*|exclusions?|disqualif\w*|(?:did not|does not|do not|don.t|doesn.t|didn.t) (?:count|fit|qualify|match|meet))\b", j['agent_response'], re.I)
            and re.search(r'\b(?:additional|another|extra|also|other|multiple|others|only|more than)\b',
                          reason.split('Required Criteria')[0], re.I)):
            flags.append('exclusion')
    return dict(check='required marks', predicted=int(not failed) if marks else None,
                checks=len(marks), failed=len(failed), errors=0, number_check=numeric,
                flags=flags, signature=failed)


def automated(tf, names):
    if 'verifier/ctrf.json' in names:
        suite = json.loads(read(tf,'verifier/ctrf.json'))['results']
        cases = suite.get('tests', [])
        count = Counter(t['status'].lower() for t in cases)
        passed, bad, errors = count['passed'], count['failed'], count['error']
        failed = [str(t.get('name','')) for t in cases if t['status'].lower() in ('failed','error')]
        source = 'CTRF cases'
    else:
        log = read(tf,'verifier/test-stdout.txt').decode(errors='replace')
        matches = re.findall(r'(?m)^=+ ([\d\w., ():\-]+?) in [\d.]+s[^\n]*=+\s*$', log)
        stats = Counter()
        if matches:
            for v, label in re.findall(r'(\d+) (passed|failed|errors?)\b', matches[-1]):
                stats[label.rstrip('s') if label.startswith('error') else label] += int(v)
        passed, bad, errors = stats['passed'], stats['failed'], stats['error']
        failed = re.findall(r'(?m)^(?:FAILED|ERROR)\s+([^\s]+::[^\s]+)', log)
        source = 'pytest log'
    verdict = int(passed > 0 and bad+errors == 0) if passed+bad+errors else None
    return dict(check=source, predicted=verdict, checks=passed+bad+errors, failed=bad,
                errors=errors, number_check=None, flags=['test-error'] if errors else [],
                signature=sorted(set(failed)))


def inspect(raw, row):
    uid = row['trial']
    f = raw/(uid+'.tgz')
    info = {'trial':uid, 'archive_sha256':sha256(f.read_bytes()).hexdigest()}
    with tarfile.open(f, 'r:gz') as tf:
        names = set(tf.getnames())
        record = json.loads(read(tf,'result.json'))
        lock = json.loads(read(tf,'lock.json'))['task']
        name, start = HUB[uid]
        dt = lambda s: datetime.fromisoformat(s.replace('Z','+00:00'))
        same_ref = (record['trial_name'] == name and abs((dt(start)-dt(record['started_at'])).total_seconds())<0.0011)
        same_id = record['id'] == uid
        info['identity'] = 'uuid' if same_id else 'name+time' if same_ref else 'unmatched'
        info['digest_match'] = lock['digest'] == row['digest']
        assert record['task_name'].split('/')[-1] == row['task'], uid
        scores = [row['score'], record['verifier_result']['rewards']['reward'],
                  float(read(tf, 'verifier/reward.txt'))]
        info['trajectory'] = 'agent/trajectory.json' in names
        if 'verifier/judge_result.json' in names:
            j = json.loads(read(tf, 'verifier/judge_result.json'))
            scores.append(j['score'])
            info.update(judge(j))
            info['_answer'] = sha256(json.dumps([j[k] for k in ('question','system_prompt','ideal_response','agent_response')]).encode()).hexdigest()
        else:
            info.update(automated(tf, names))
        info['scores_match'] = len(set(scores)) == 1
    if info['identity']=='unmatched' or not info['digest_match'] or not info['scores_match']:
        info['flags'].append('record-mismatch')
    if info['predicted'] is None:
        info['flags'].append('no-rollup')
    elif info['predicted'] != row['score']:
        info['flags'].append('check-score-disagreement')
    return info


def build(raw):
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda r: inspect(raw,r), ROSTER))
    by_failure, copies = defaultdict(list), defaultdict(set)
    for r, s in zip(ROSTER,rows):
        key = (r['benchmark'],r['task'],r['digest'])
        if s['signature'] and r['score']==0:
            by_failure[key+tuple(s['signature'])].append(s)
        if '_answer' in s:
            copies[key+(s['_answer'],)].add(r['score'])
    for r,s in zip(ROSTER,rows):
        if '_answer' in s:
            key = (r['benchmark'],r['task'],r['digest'],s.pop('_answer'))
            if len(copies[key])>1:
                s['flags'].append('identical-input-disagreement')
        sig = s.pop('signature')
        s['failure_key'] = sha256(json.dumps(sig).encode()).hexdigest()[:16] if sig else ''
    for group in by_failure.values():
        if len(group)>1:
            for s in group:
                s['flags'].append('recurring-failure')
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw', type=Path)
    args = p.parse_args()
    rows = build(args.raw)
    out = args.raw.parent/'screen.json'
    out.write_text(json.dumps(rows,indent=2)+'\n')
    for key in ['identity','digest_match','scores_match','trajectory','check','number_check','predicted']:
        print(key,Counter(r[key] for r in rows))
    print('flags', Counter(v for r in rows for v in r['flags']))
    published = HERE/'screen.json'
    if published.exists() and json.loads(published.read_text()) != rows:
        raise ValueError('Screen does not match the published run')
