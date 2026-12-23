"""Replay the ten pinned Terminal-Bench artifact contracts on both test trees."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tarfile
import time
from uuid import UUID, uuid4

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE/'tb_sources.json').read_text())['sources']
INPUTS = {
 'fin-saccr-rwa':'app/inputs/portfolio.csv app/output/sa_ccr_results.csv app/output/sa_ccr_workings.xlsx',
 'heat-pump-warranty':'audit/decisions.json audit/decision_events.jsonl',
 'intrastat-meldung':'shared/sop/05-reconciliation-memo.schema.json var/lib/intrastat-runtime/compliance-hub.json var/lib/intrastat-runtime/dms.json var/lib/intrastat-runtime/idev.json workspace/out/reconciliation.json',
 'legacy-utility-triage':'audit/action_log.jsonl',
 'music-harmony':'app/harmony.mxl',
 'photonic-waveguide-routing':'app/routing_result_1.json',
 'production-planning':'app/output/erp_writeback.sql app/output/mes_writeback.sql app/output/wms_writeback.sql',
 'satb-audio-transcription':'app/score.musicxml',
 'sound-change-cascade':'app/rules.json app/ordering.txt',
 'telecom-entity-resolution':'app/output/customer_clusters.json',
}
PY13 = {'satb-audio-transcription','photonic-waveguide-routing','heat-pump-warranty','legacy-utility-triage','intrastat-meldung','production-planning'}


def source(root, task, release):
    folder = (root/(release+'-'+task)).resolve()
    pinned = PINS[release]['tasks'][task]['files']
    actual = {}
    for p in [folder/'instruction.md',*(folder/'tests').rglob('*')]:
        if p.is_symlink():
            raise ValueError('Unexpected symlink')
        if p.is_file():
            actual[p.relative_to(folder).as_posix()] = sha256(p.read_bytes()).hexdigest()
    assert actual == {k:v['sha256'] for k,v in pinned.items()},task
    # Public grader code only. The host cache is mode 0700 and the container
    # drops DAC_OVERRIDE, so its bind mount must be readable independently.
    for item in (folder/'tests',*(folder/'tests').rglob('*')):
        item.chmod(0o755 if item.is_dir() else 0o644)
    return str(folder/'tests')


def payload(raw,row):
    uid=str(UUID(row['trial']))
    task=row['task']
    assert row['digest']==PINS['4.0.0']['tasks'][task]['digest']
    with tarfile.open(raw/(uid+'.tgz'),'r:gz') as f:
        members=f.getmembers()
        def read(name):
            found=[m for m in members if m.name==name]
            if not found:
                return None
            assert len(found)==1 and found[0].isfile() and 0<=found[0].size<=32<<20
            return f.extractfile(found[0]).read()
        result=json.loads(read('result.json'))
        assert json.loads(read('lock.json'))['task']['digest']==row['digest']
        assert result['trial_name']==row['name'] and result['task_name'].split('/')[-1]==task
        assert result['verifier_result']['rewards']['reward']==row['score']
        values={}
        for name in INPUTS[task].split():
            data=read('artifacts/'+name)
            if data is not None:
                values[name]=base64.b64encode(data).decode('ascii')
        return dict(trial=uid,inputs=values)


def run(group,args):
    task=group[0]['task']
    base,head=(source(args.files,task,v) for v in ('4.0.0','4.1.0'))
    image='reward-order:tb41-py'+('13' if task in PY13 else '12')
    if task=='satb-audio-transcription':
        image='reward-order:tb41-satb'
    job='ro-pair-'+uuid4().hex[:12]
    cmd=['docker','run','--name',job,'--rm','-i','--pull','never','--read-only','--network','none',
         '--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit','144','--memory','1600m','--cpus','1.5',
         '--env','HOME=/tmp','--env','OPENBLAS_NUM_THREADS=1','--env','OMP_NUM_THREADS=1',
         '-v',base+':/base:ro','-v',head+':/head:ro','-v',str(HERE/'tb_inside.py')+':/runner.py:ro']
    for p in ('/tmp','/app','/logs','/tests','/audit','/workspace','/var/lib/intrastat-runtime','/opt','/shared'):
        cmd+=['--tmpfs',p+':rw,nosuid,nodev,size=180m']
    cmd += [image,'python','-I','/runner.py']
    items=[]
    for row in group:
        part=payload(args.raw,row)
        items.append(part)
    encoded=b''.join(json.dumps(p,separators=(',',':')).encode()+b'\n' for p in items)
    try:
        proc=subprocess.run(cmd,input=encoded,capture_output=True,timeout=675*len(group)+90)
    except subprocess.TimeoutExpired:
        subprocess.run(['docker','rm','-f',job],capture_output=True)
        raise
    if proc.returncode:
        (args.out/(job+'.err')).write_bytes(proc.stderr)
        error=proc.stderr.decode('utf-8',errors='replace')
        classes=['PermissionError','FileNotFoundError','OSError','CalledProcessError','JSONDecodeError','ValueError','AssertionError','RuntimeError','TypeError','KeyError']
        diagnosis=next((c for c in classes if c in error),'container startup')
        frames=[s.split('line ')[-1].split(',')[0] for s in error.splitlines()
                if 'File "/runner.py", line ' in s and s.split('line ')[-1].split(',')[0].isdigit()]
        raise RuntimeError(f'Container {job} exited {proc.returncode}: {diagnosis}, runner frames {frames}')
    lines=proc.stdout.splitlines()
    assert len(lines)==len(items)
    for row,part,line in zip(group,items,lines):
        record=json.loads(line)
        assert part['trial']==record['trial']==row['trial']
        record['artifact_count']=len(part['inputs'])
        record['input_sha256']=sha256(json.dumps(part['inputs'],sort_keys=True).encode()).hexdigest()
        record['task']=task
        record['recorded']=row['score']
        (args.out/(record['trial']+'.json')).write_text(json.dumps(record)+'\n')
        b,h=record['base'],record['head']
        print(task,record['trial'][:8],row['score'],b['score'],h['score'],b['issue'],h['issue'],flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw',type=Path)
    p.add_argument('files',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--workers',type=int,choices=range(1,7),default=3)
    p.add_argument('--batch',type=int,choices=range(1,13),default=6)
    p.add_argument('--limit',type=int)
    p.add_argument('--tasks',nargs='+',choices=sorted(INPUTS))
    p.add_argument('--available',action='store_true')
    args=p.parse_args()
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    os.umask(0o077)
    args.out.mkdir(exist_ok=True,parents=True)
    rows=json.loads((HERE/'roster.json').read_text())
    groups=[]
    for task in args.tasks or INPUTS:
        todo=[r for r in rows if r['benchmark']=='terminal-bench-4.0' and r['task']==task and
              not (args.out/(r['trial']+'.json')).exists() and
              (not args.available or (args.raw/(r['trial']+'.tgz')).exists())][:args.limit]
        for i in range(0,len(todo),args.batch):
            groups.append((i,todo[i:i+args.batch]))
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(lambda q:run(q[1],args), sorted(groups,key=lambda q:q[0])))


if __name__=='__main__':
    main()
