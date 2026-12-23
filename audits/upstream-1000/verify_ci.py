"""Reconstruct hosted JSON summaries from the release and check each downloaded file digest."""
from hashlib import sha256
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def load(path):
    return json.loads((HERE/path).read_bytes())


def verify():
    tb=load('tb_results.json')
    snow=load('plans/data-eng-bench.json')
    del snow['summary']
    snow.update(pairs=load('snow_results.json'), summary=dict(attempts=234,changed_tasks=39,
                eligible=18,paired=18,gained=6,lost=0,unpaired=0))
    inventory=load('ci.json')
    assert len(inventory)==len({r['id'] for r in inventory})==len({r['name'] for r in inventory})==20
    found=[]
    for artifact in inventory:
        name=artifact['name']
        if name=='grader-impact':
            assert artifact['run']==51280764313
            obj=snow
        else:
            assert artifact['run']==51279974606
            task,index=name.removeprefix('replay-').rsplit('-',1)
            count=sum(a['name'].startswith('replay-'+task+'-') for a in inventory)
            obj=[x for x in tb if x['task']==task][int(index)::count]
            assert obj
            found.extend(x['trial'] for x in obj)
        doc=(json.dumps(obj,indent=2)+'\n').encode()
        assert sha256(doc).hexdigest()==artifact['json_sha256'],name
    assert len(found)==len(set(found))==len(tb)==620
    print('Rebuilt 20 hosted JSON reports and verified their file hashes')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    verify()
