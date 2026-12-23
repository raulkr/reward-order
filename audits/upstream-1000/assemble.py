"""Validate downloaded CI shards before producing the public, sorted TB replay file."""
import argparse
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(p.read_bytes())


def validate(item, r):
    assert set(item)=={'trial','base','head','artifact_count','input_sha256','task','recorded','status','delta'}
    assert (item['trial'],item['task'],item['recorded']) == (r['trial'],r['task'],r['score'])
    assert re.fullmatch('[0-9a-f]{64}',item['input_sha256'])
    for stage in (item['base'],item['head']):
        assert set(stage)<=set('score exit issue checks failed failure_signature'.split())
        assert stage['score'] in (None,0,1)
        assert stage['issue'] in ('','timeout','no-binary-reward','test-error','setup','launcher',
                                  'unreadable-ctrf','traceback','invalid-reward','reward-conflict')
        assert bool(stage['issue'])==(stage['score'] is None)
        assert re.fullmatch('(?:[0-9a-f]{64})?',stage.get('failure_signature',''))
    b,h=item['base']['score'],item['head']['score']
    reason='paired'
    if not item['artifact_count']:
        reason='no-saved-output'
    elif None in (b,h):
        reason='replay-error'
    elif b!=r['score']:
        reason='baseline-mismatch'
    assert item['status']==reason and item['delta']==(h-b if reason=='paired' else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('--write',action='store_true',help='Write instead of verifying the release data')
    args=p.parse_args()
    rows=[r for r in read(HERE/'roster.json') if r['benchmark']=='terminal-bench-4.0']
    parts=sorted(args.directory.glob('replay-*/summary.json'))
    assert len(parts)==19, len(parts)
    found={}
    for path in parts:
        task,idx=path.parent.name.removeprefix('replay-').rsplit('-',1)
        count=8 if task=='photonic-waveguide-routing' else 2 if task in ('heat-pump-warranty','legacy-utility-triage') else 1
        assert 0<=int(idx)<count
        trials=[r for r in rows if r['task']==task][int(idx)::count]
        data=read(path)
        assert len(data)==len(trials)>0
        for row,item in zip(trials,data):
            validate(item,row)
            assert row['trial'] not in found
            found[row['trial']]=item
    assert len(found)==len(rows)==620
    result=[found[r['trial']] for r in rows]
    dest=HERE/'tb_results.json'
    if args.write:
        dest.write_text(json.dumps(result,indent=2)+'\n')
    assert read(dest)==result
    print('Verified',len(parts),'shards and',len(result),'trials')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    main()
