"""Read a signed-off comparison plan, replay one task shard and emit summaries only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import os
from hashlib import file_digest
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import tb_sources
import tb_replay
from fetch import fetch_rows

def load(file):
    return json.loads((HERE/file).read_text())

def plan():
    pins=load('tb_sources.json')
    entries=[]
    for task in sorted(tb_replay.INPUTS):
        original,new=[pins['sources'][k]['tasks'][task]['files'] for k in tb_sources.VERSIONS]
        delta=sorted(k for k in original.keys()|new.keys() if original.get(k)!=new.get(k))
        assert delta==pins['changes'][task] and 'instruction.md' not in delta
        if delta:
            count=8 if task.startswith('photonic') else 2 if task in ('heat-pump-warranty','legacy-utility-triage') else 1
            entries.extend(dict(task=task,index=i,parts=count) for i in range(count))
    return entries

def export(rows,cache):
    results=[]
    for r in rows:
        record=json.loads((cache/(r['trial']+'.json')).read_text())
        assert record['trial']==r['trial'] and record['task']==r['task'] and record['recorded']==r['score']
        for version in ['base','head']:
            stage=record[version]
            for k in list(stage):
                if k.startswith('_'):
                    del stage[k]
        b,h=record['base'],record['head']
        status='paired'
        if not record['artifact_count']:
            status='no-saved-output'
        elif record['artifact_count']!=len(tb_replay.INPUTS[r['task']].split()):
            status='partial-output'
        elif b['score'] is None or h['score'] is None:
            status='replay-error'
        elif b['score']!=r['score']:
            status='baseline-mismatch'
        record['status']=status
        record['delta']=h['score']-b['score'] if status=='paired' else None
        results.append(record)
    return results

def run(args):
    assert vars(args)['task'] in tb_replay.INPUTS
    task=args.task
    job=next(e for e in plan() if e['task']==task and e['index']==args.index)
    pins=load('tb_sources.json')
    rows=[r for r in load('roster.json') if r['task']==task and r['benchmark']=='terminal-bench-4.0'][args.index::job['parts']]
    if getattr(args,'first',False):
        rows=rows[:1]
    tmp=args.work.resolve()
    tmp.mkdir(parents=True,exist_ok=True)
    os.umask(0o077)
    base=tmp/'upstream'
    tb_sources.TASKS=[task]
    actual=tb_sources.compare(base,False)
    for version in tb_sources.VERSIONS:
        assert actual['sources'][version]['tasks'][task]==pins['sources'][version]['tasks'][task]
    assert actual['changes'][task]==pins['changes'][task]
    assert all(r['digest']==actual['sources']['4.0.0']['tasks'][task]['digest'] for r in rows)
    print('Verified both GitHub revisions and the Harbor task digests for',task,flush=True)
    raw=tmp/'raw'
    if args.raw:
        raw=args.raw.resolve()
    fetch_rows(rows,raw,4)
    archive_pins={r['trial']:r['archive_sha256'] for r in load('archives.json')}
    for row in rows:
        with (raw/(row['trial']+'.tgz')).open('rb') as handle:
            if file_digest(handle,'sha256').hexdigest()!=archive_pins[row['trial']]:
                raise ValueError('Unexpected archive hash')
    if not args.built:
        py='13' if task in tb_replay.PY13 else '12'
        image=HERE.parent/'terminal-bench-4.1/images'
        subprocess.run(['sh',str(image/'build.sh'),py],check=True)
        if task=='satb-audio-transcription':
            subprocess.run(['docker','build','-t','reward-order:tb41-satb','-'],check=True,
                input=b'FROM reward-order:tb41-py13\nRUN pip install --only-binary=:all: --no-cache-dir lxml==5.4.0\n')
    args.raw=raw
    args.files=base/'files'
    args.out=tmp/'pairs'
    args.out.mkdir(exist_ok=True)
    groups=[rows[i:i+3] for i in range(0,len(rows),3)]
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(lambda group:tb_replay.run(group,args),groups))
    result=export(rows,args.out)
    (tmp/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print('Matched',sum(d['status']=='paired' for d in result),'of',len(result),
          'changed',sum(d['delta'] in (-1,1) for d in result))

if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    if sys.argv[1:]==['plan']:
        print(json.dumps({'include':plan()},separators=(',',':')))
    else:
        p=argparse.ArgumentParser(description=__doc__)
        p.add_argument('work',type=Path)
        p.add_argument('task')
        p.add_argument('index',type=int)
        p.add_argument('--workers',type=int,default=3,choices=range(1,5))
        p.add_argument('--first',action='store_true')
        p.add_argument('--built',action='store_true')
        p.add_argument('--raw',type=Path)
        run(p.parse_args())
