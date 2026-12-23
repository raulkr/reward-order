"""Join audited Git trees, frozen trial identities and replays, and build the public evidence."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
import re
from assemble import read, validate

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PUBLIC=ROOT/'docs/upstream-1000'
sys.path.insert(0,str(ROOT/'integration/upstream'))
import impact
LABELS={'terminal-bench-4.0':'Terminal-Bench 4.0 → 4.1','data-eng-bench':'Data Engineering Bench',
        'enterprise-2.0':'Enterprise-Bench 2.0','terminal-bench-2.1':'Terminal-Bench 2.1'}
REPOS={'terminal-bench-4.0':'harbor-framework/terminal-bench','data-eng-bench':'Snowflake-Labs/data-eng-bench',
       'enterprise-2.0':'devrev/enterprise-bench','terminal-bench-2.1':'harbor-framework/terminal-bench-2-1'}
PINS={'terminal-bench-4.0':read(HERE/'tb_sources.json')['sources']['4.1.0']['commit'],
      'data-eng-bench':read(HERE/'snow_scan.json')['commit'],'enterprise-2.0':read(HERE/'pins.json')['head'],
      'terminal-bench-2.1':'12b7565679ce5006230b820666353673a133db93'}


def by_id(records,n):
    found={r['trial']:r for r in records}
    assert len(records)==len(found)==n
    return found


def tally(rows):
    pairs=[r for r in rows if r['status']=='paired']
    n=sum(r['delta']!=0 for r in pairs)
    up=sum(r['delta']==1 for r in pairs)
    down=sum(r['delta']==-1 for r in pairs)
    old=sum(r['baseline'] for r in pairs)
    new=sum(r['replay'] for r in pairs)
    assert n==up+down and new-old==up-down
    return dict(attempts=len(rows),tasks=len({(r['benchmark'],r['task']) for r in rows}),
        recorded_passes=sum(r['recorded'] for r in rows),
        changed_tasks=len({(r['benchmark'],r['task']) for r in rows if r['changed_files']}),
        changed_files=sum({(r['benchmark'],r['task']):r['changed_files'] for r in rows}.values()),
        affected=sum(bool(r['changed_files']) for r in rows),
        eligible=sum(r['route']=='ready' for r in rows),paired=len(pairs),
        old_passes=old,new_passes=new,changed=n,gained=up,lost=down,stable=len(pairs)-n,
        exclusions=dict(Counter(r['status'] for r in rows if r['status']!='paired')))


def study():
    roster=by_id(read(HERE/'roster.json'),1000)
    archives=by_id(read(HERE/'archives.json'),1000)
    assert archives.keys()==roster.keys()
    for key in ['trial','archive_sha256','trajectory_sha256']:
        ids={r[key] for r in archives.values()}
        assert len(ids)==1000
        for name in ['replay-84/archives.json','attempts-1000/screen.json']:
            assert ids.isdisjoint(r[key] for r in read(HERE.parent/name) if key in r)
    tasks={}
    for profile in LABELS:
        plan=read(HERE/'plans'/(profile+'.json'))
        assert plan['profile']==profile and plan['commit']==PINS[profile]
        catalog=impact.catalogs(profile)
        assert len(catalog)==len(plan['tasks'])
        for t in plan['tasks']:
            digest,old,new,kind=catalog[t['task']]
            assert digest==t['digest']
            assert (t['route'],t['changed'])==impact.classify(old,new,new,kind)
            tasks[profile,t['task']]=t
    assert Counter((r['benchmark'],r['task']) for r in roster.values())=={k:t['attempts'] for k,t in tasks.items()}
    tb=by_id(read(HERE/'tb_results.json'),620)
    snow=by_id(read(HERE/'snow_results.json'),18)
    assert tb.keys().isdisjoint(snow)
    rows=[]
    for uid,r in roster.items():
        a=archives[uid]
        profile,task=r['benchmark'],r['task']
        t=tasks[profile,task]
        assert r['digest']==t['digest'] and a['digest_match'] and a['score']==r['score'] in (0,1)
        assert a['identity'] in ('uuid','name+time')
        row=dict(benchmark=profile,task=task,trial=uid,agent=r['agent'],model=r['model'],job=r['job'],
                 recorded=r['score'],baseline=None,replay=None,delta=None,status=t['route'],
                 route=t['route'],changed_files=len(t['changed']),task_digest=r['digest'],
                 revision=PINS[profile],input_sha256=None,identity=a['identity'],
                 archive_sha256=a['archive_sha256'],trajectory_sha256=a['trajectory_sha256'])
        if t['route']=='ready':
            if profile=='terminal-bench-4.0':
                item=tb.pop(uid)
                validate(item,r)
                row['input_sha256']=item['input_sha256'] if item['artifact_count'] else None
                before,after=item['base']['score'],item['head']['score']
            else:
                assert profile=='data-eng-bench'
                item=snow.pop(uid)
                assert item['task']==task and a['archive_sha256']==item['archive_sha256']
                assert item['archived']==item['original'] and item['baseline_matches']
                assert item['original']['state']==item['upstream']['state']=='scored'
                before,after=item['original']['reward'],item['upstream']['reward']
                assert (item['baseline'],item['replay'])==(before,after)
                row['input_sha256']=item['overlay_sha256']
                if task=='dbt-cart-abandonment-recovery':
                    ev=item['evidence']
                    assert ev['archive_final_score_name_error'] and ev['baseline_final_score_name_error']
                    assert not ev['upstream_final_score_name_error']
            assert (row['input_sha256'] is None or re.fullmatch('[a-f0-9]{64}',row['input_sha256']))
            row['status']=item['status']
            if item['status']=='paired':
                assert before==r['score'] and after in (0,1) and item['delta']==after-before
                row.update(baseline=before,replay=after,delta=after-before)
            else:
                assert item['delta'] is None
        rows.append(row)
    assert not tb and not snow
    summary=tally(rows)
    assert [summary[k] for k in ('tasks','recorded_passes','changed_tasks','affected','eligible')]==[153,622,50,856,638]
    assert 1000==summary['paired']+sum(summary['exclusions'].values())
    benchmark=[dict(benchmark=k,label=v,repository=REPOS[k],revision=PINS[k],
                    **tally([r for r in rows if r['benchmark']==k])) for k,v in LABELS.items()]
    targeted=[dict(benchmark=k,task=t,**tally([r for r in rows if (r['benchmark'],r['task'])==(k,t)]))
              for (k,t),desc in tasks.items() if desc['route']=='ready']
    return dict(study='upstream-1000',version='0.9.0',date='2026-12-23',
                method='https://github.com/raulkr/reward-order/tree/v0.9.0/audits/upstream-1000',
                interpretation='Selected archived trials. Only paired rows have comparable scores. No official rewards changed. A delta does not establish correctness.',
                summary=summary,benchmarks=benchmark,replayed_tasks=targeted,rows=rows)


def files(data):
    stream=StringIO(newline='')
    w=csv.DictWriter(stream,list(data['rows'][0]),lineterminator='\n')
    w.writeheader()
    for row in data['rows']:
        assert all(not re.match(r'^\s*[=+@-]',v) for v in row.values() if isinstance(v,str))
        w.writerow(row)
    return {'results.json':json.dumps(data,ensure_ascii=False,indent=2)+'\n','results.csv':stream.getvalue()}


def main():
    if not __debug__:
        raise SystemExit('Enable assertions')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    args=p.parse_args()
    data=study()
    print(data['summary'])
    for entry in data['replayed_tasks']:
        print(entry['task'],entry['paired'],entry['old_passes'],entry['new_passes'],entry['exclusions'])
    from render import render
    contents=files(data)
    contents['index.html']=render(data)
    for name,body in contents.items():
        if args.write:
            PUBLIC.mkdir(exist_ok=True,parents=True)
            (PUBLIC/name).write_bytes(body.encode())
        assert (PUBLIC/name).read_bytes()==body.encode(), name
        print(name,sha256(body.encode()).hexdigest())


if __name__=='__main__':
    main()
