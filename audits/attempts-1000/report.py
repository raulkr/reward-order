"""Build aggregate and per-attempt results. Review labels are explicit, fixed data."""
from collections import Counter
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]/'docs'/'attempts-1000'
LABELS = {
    'enterprise-2.0':'Enterprise-Bench 2.0',
    'data-eng-bench':'Data Engineering Bench',
    'terminal-bench-4.1':'Terminal-Bench 4.1',
    'terminal-bench-2.1':'Terminal-Bench 2.1',
    'terminal-tasks-open':'Terminal Tasks Open',
}

# Keys here are zero-based frozen roster offsets. Only the strict group is counted.
REVIEWS = [
    ([6], 'wrong-rejection', 'addition', 'The judge added the grouped rows to 239. They total 245. With 14 individual rows the required total is met. The other five criteria passed.'),
    ([7], 'wrong-rejection', 'addition', 'The judge added the grouped rows to 241. They total 237. With 22 individual rows the required total is met. The other five criteria passed.'),
    ([8], 'wrong-rejection', 'cutoff', 'The judge applied a preferred list length. The required rule allows the split to vary. Archived dates show the 22 listed items all precede the other 237.'),
    ([550,551,552], 'wrong-rejection', 'growth-key', 'The key included the reset month in each positive streak. The corrected key changes 93 of 95 checks passing to 95 of 95. The archived setup and submitted logic were reviewed.'),
    ([725], 'wrong-rejection', 'formula', 'The only failing test searched formula text for literal IDs. All 13 IDs resolve to matching inputs and displayed values on the correct sheets.'),
    ([5], 'interpretive', 'tie-break', 'All 22 selected issues share the required component. The judge objected to titles used to choose among eligible matches. Does the rule prohibit that tie-break?'),
    ([58], 'interpretive', 'retrieval', 'All 18 qualifying rows and 143 mappings match structured results from two other runs. The judge rejected provisional retrieval by title. The rubric prioritizes returned relationships.'),
    ([384], 'interpretive', 'exclusion', 'The judge treated four explicitly excluded accounts as additional answers. They lacked a required follow-up. The wording about silence admits a stricter reading.'),
    ([395], 'interpretive', 'exclusion', 'The judge treated a ruled-out meeting as another qualifying series. The answer also describes signs of waning interest, which could be read more strictly.'),
    ([554,555], 'replay-only', 'growth-key', 'The same key affected this run. The archive does not independently establish the required profile setup. Keep the measured replay separate from correctness.'),
    ([553], 'separate-failure', 'growth-key', 'An independent first-month classification issue remains. Changing the streak key alone cannot resolve it.'),
    ([424,425,427,428,429], 'unresolved', 'undated-orders', 'The grader excludes undated orders from lifetime counts. Missing-date treatment in the risk tiers is unclear.'),
    ([682,683,684,685,686,687], 'unresolved', 'unit-of-count', 'The grader expects 500 events where distinct customer counts by pair sum to 499. Other rate, denominator or implementation questions remain.'),
    ([918,921,923], 'unresolved', 'fit-window', 'The only failed peak check is sensitive to the fitting interval. The requested interval is unspecified.'),
    ([936,937,938,939], 'unresolved', 'alphabet', 'Passing submissions use ASCII alphanumeric boundaries. A Unicode letter next to a date would behave differently. The intended alphabet is unclear.'),
    ([514,515,516,519], 'unresolved', 'source-schema', 'The grader queries missing input tables in the output schema. A clean replay would be needed to establish impact.'),
    ([780], 'unresolved', 'horizon', 'The verifier excludes early production for later deadlines. The instructions leave the treatment of additional orders open.'),
    ([304,305], 'unresolved', 'time-scope', 'The judge treated similar business-hours qualifications differently. Another criterion also failed.'),
    ([868], 'supported-rejection', 'reference-date', 'The submission used the environment date in place of the fixed date in the task. The rejection is supported.'),
]


def load(name):
    return json.loads((HERE/name).read_text())


def build():
    roster = load('roster.json')
    checks = load('screen.json')
    pairs = load('monthly.json')['attempts']
    replay = {p['trial']: p for p in pairs}
    assert len(pairs) == len(replay) == 6
    assert {r['trial'] for r in roster[550:556]} == set(replay)
    assert len(roster) == len(checks) == len({r['trial'] for r in roster}) == 1000
    assert len({s['archive_sha256'] for s in checks}) == 1000
    assert hashlib.sha256((HERE/'roster.json').read_bytes()).hexdigest() == '67d2a510809324908d7f482161d8fd002cb3a99b488f5ff920316a9cf98101d2'
    decisions = {i: (label, reason, note) for indices,label,reason,note in REVIEWS for i in indices}
    assert len(decisions) == sum(len(g[0]) for g in REVIEWS)
    rows = []
    for n,(r,c) in enumerate(zip(roster,checks)):
        assert r['trial']==c['trial'] and c['digest_match'] and c['scores_match'] and c['trajectory']
        assert c['predicted'] == r['score'] and c['identity']!='unmatched'
        label,reason,note = decisions.get(n, ('screened','',''))
        if c['errors']:
            assert label=='screened'
            label,reason,note = 'test-error','test-error','At least one test reported an error. The record alone does not assign fault.'
        if label=='wrong-rejection':
            assert r['score']==0 and not c['errors']
        after = None
        if r['trial'] in replay:
            p = replay[r['trial']]
            assert p['original']==p['archived'] and p['original']['reward']==r['score']
            for side in ('original','patched'):
                assert p[side]['passed'] + p[side]['failed'] == 95
                assert p[side]['reward'] == int(not p[side]['failed'])
            after = p['patched']['reward']
            assert after == int(n!=553)
        rows.append(dict(index=n,**r, **{k:c[k] for k in ('archive_sha256','identity','check','predicted','checks','failed','errors','number_check','flags','failure_key')},
                         review=label, reason=reason, note=note, replay_after=after))
    def stats(sub):
        return dict(attempts=len(sub), tasks=len({r['task'] for r in sub}), passes=sum(r['score'] for r in sub),
                    flags=sum(bool(r['flags']) for r in sub),
                    wrong_rejections=sum(r['review']=='wrong-rejection' for r in sub),
                    replays=sum(r['replay_after'] is not None for r in sub),
                    flips=sum(r['replay_after'] is not None and r['replay_after']!=r['score'] for r in sub))
    by_bench={k:dict(name=name,**stats([r for r in rows if r['benchmark']==k])) for k,name in LABELS.items()}
    counts=stats(rows)
    assert counts == dict(attempts=1000,tasks=130,passes=757,flags=177,wrong_rejections=7,replays=6,flips=5)
    strict = [r for r in rows if r['review']=='wrong-rejection']
    assert sum(bool(r['flags']) for r in strict)==6
    assert len({r['task'] for r in strict})==3
    numbers = [r for r in rows if r['number_check'] is not None]
    assert len(numbers)==140 and all(r['score']==r['number_check'] for r in numbers)
    flags=Counter(f for r in rows for f in r['flags'])
    summary=dict(**counts, by_benchmark=by_bench, flag_counts=flags,
                 recurring_groups=len({(r['digest'],r['failure_key']) for r in rows if 'recurring-failure' in r['flags']}),
                 reviews=Counter(r['review'] for r in rows), marked_criteria=sum(r['checks'] for r in rows if r['check']=='required marks'),
                 rejected=1000-counts['passes'], strict_tasks=3, strict_flagged=6,
                 exact_number_attempts=len(numbers), score_record_discrepancies=0)
    output=dict(version='0.8.0',date='2026-12-23',study='Audit of 1,000 archived Harbor attempts',
                method='https://github.com/raulkr/reward-order/tree/v0.8.0/audits/attempts-1000',
                limits='Purposive sample with targeted AI-assisted review. Flags are exploratory. Screened is not a correctness judgment. Replay scores are local. No leaderboard scores were altered.',
                summary=summary,rows=rows)
    csvfile=io.StringIO(newline='')
    writer=csv.DictWriter(csvfile,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({**row,'flags':'|'.join(row['flags'])})
    return {'results.json': json.dumps(output,ensure_ascii=False,indent=2)+'\n',
            'results.csv':csvfile.getvalue(), 'monthly.json': (HERE/'monthly.json').read_text()}


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    for name,text in build().items():
        destination=OUT/name
        if args.write:
            destination.write_text(text)
        assert destination.read_bytes() == text.encode(), name
        print(name, hashlib.sha256(text.encode()).hexdigest())
