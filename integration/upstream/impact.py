"""Compare the checked-out Git tree to the archived Harbor graders, with optional paired replay."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / 'audits/upstream-1000'
sys.path.insert(0, str(AUDIT))
PROFILES = ('terminal-bench-4.0','terminal-bench-2.1','data-eng-bench','enterprise-2.0')


def load(name):
    return json.loads((AUDIT/name).read_text())


def catalogs(profile):
    if profile=='terminal-bench-4.0':
        a, b = (load('tb_sources.json')['sources'][v]['tasks'] for v in ('4.0.0','4.1.0'))
        def tests(v):
            return {k:d['sha256'] for k,d in v['files'].items() if k.startswith('tests/')}
        return {t:(a[t]['digest'],tests(a[t]),tests(b[t]),'docker') for t in a}
    if profile=='terminal-bench-2.1':
        return {r['task']:(r['digest'],r['hub'],r['git'],'unsupported') for r in load('tb21_scan.json')}
    if profile=='data-eng-bench':
        return {r['task']:(r['digest'],r['archive'],r['upstream'],'docker' if r['candidate'] else 'connection-only')
                for r in load('snow_scan.json')['tasks']}
    if profile!='enterprise-2.0':
        raise ValueError('Unknown benchmark')
    originals=load('enterprise_files.json')
    result={}
    for r in load('pins.json')['tasks']:
        old=originals[r['task']]
        updated=old.copy()
        for change in r['changed_files']:
            suffix=change['path'].split('/',2)[-1]
            if suffix.startswith('tests/'):
                assert old[suffix]==change['original']
                updated[suffix]=change['updated']
        result[r['task']]=(r['digest'],old,updated,'judge-required')
    return result


def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args])


def files(repo,commit,folder,task):
    prefix=f'{folder}/{task}/'
    tree=git(repo,'ls-tree','-r','-z','-l',commit,'--',prefix+'tests/').split(b'\0')
    result={}
    for entry in filter(None,tree):
        meta,name=entry.split(b'\t',1)
        mode,kind,oid,size=meta.decode().split()
        if kind!='blob' or mode not in ('100644','100755') or int(size)>50<<20:
            raise ValueError('Expected a bounded regular file in the test tree')
        path=name.decode().removeprefix(prefix)
        if not path.startswith('tests/'):
            raise ValueError('Unexpected grader path')
        result[path]=sha256(git(repo,'cat-file','blob',oid)).hexdigest()
    return result


def classify(old,expected,current,kind):
    changed=sorted(n for n in old.keys()|current.keys() if old.get(n)!=current.get(n))
    if not changed:
        status='unchanged'
    elif not current:
        status='missing'
    elif kind=='judge-required':
        status='judge-required'
    elif current!=expected or kind=='unsupported':
        status='unreviewed-tree'
    elif kind=='connection-only':
        status='connection-only'
    else:
        status='ready'
    return status,changed


def scan(repo,ref,folder,profile):
    if not re.fullmatch(r'HEAD|[0-9a-f]{40}',ref):
        raise ValueError('Use HEAD or a full commit SHA')
    if not re.fullmatch('[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*',folder):
        raise ValueError('Use the relative task directory')
    commit=git(repo,'rev-parse','--verify',ref+'^{commit}').decode().strip()
    trials=Counter((r['task'],r['digest']) for r in load('roster.json') if r['benchmark']==profile)
    tasks=[]
    for name,(digest,base,approved,kind) in sorted(catalogs(profile).items()):
        count=trials[name,digest]
        assert count and re.fullmatch('[a-z0-9-]+',name)
        current=files(repo,commit,folder,name)
        status,delta=classify(base,approved,current,kind)
        tasks.append(dict(task=name,digest=digest,attempts=count,changed=delta,route=status))
    if len(tasks)!=len(trials) or all(t['route']=='missing' for t in tasks):
        raise ValueError('Unexpected task layout or incomplete catalog')
    return dict(profile=profile,commit=commit,attempts=sum(trials.values()),tasks=tasks)


def replay(report,repo,work):
    """Run pinned verifier snapshots only after the checkout matched the published hash map."""
    targets={t['task'] for t in report['tasks'] if t['route']=='ready'}
    if not targets:
        return []
    from fetch import fetch_rows
    cohort=[r for r in load('roster.json') if r['benchmark']==report['profile'] and r['task'] in targets]
    results=[]
    if report['profile']=='data-eng-bench':
        import snow_scan, snow_play
        from concurrent.futures import ThreadPoolExecutor
        raw=work/'raw'
        fetch_rows(cohort,raw)
        src=work/'src'
        # Reject any unreviewed substitution. Compare the pinned base to bytes from this checkout.
        for task in sorted(targets):
            pin=snow_play.PINS['tasks'][task]
            snapshots=[snow_scan.hub_files(task,pin['digest']),snow_scan.upstream_files(repo,report['commit'],task)]
            for side,contents in zip(('archive','upstream'),snapshots):
                if {k:sha256(v).hexdigest() for k,v in contents.items()}!=pin[side]:
                    raise ValueError('Unapproved verifier')
                for filename,blob in contents.items():
                    path=src/side/task/filename
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.parent.chmod(0o755)
                    path.write_bytes(blob)
                    path.chmod(0o644)
        subprocess.run(['docker','pull',snow_play.grade.IMAGE],check=True)
        snow_play.data_agent.READERS.add('echo')
        out=work/'pairs'
        out.mkdir()
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda r:snow_play.invoke(r,raw,src,out),cohort))
        results=[snow_play.report(r,raw,out) for r in cohort]
    elif report['profile']=='terminal-bench-4.0':
        import hosted
        for part in hosted.plan():
            task=part['task']
            if task not in targets:
                continue
            with tempfile.TemporaryDirectory(dir=work) as part_dir:
                dst=Path(part_dir)
                hosted.run(argparse.Namespace(task=task,index=part['index'],raw=None,work=dst,built=False,workers=3))
                results.extend(json.loads((dst/'summary.json').read_text()))
    assert len(results)==len(cohort) and {t['trial'] for t in results}=={t['trial'] for t in cohort}
    return results


def main():
    if not __debug__:
        raise SystemExit('Checks require Python assertions')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile',choices=PROFILES)
    p.add_argument('repo',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--ref',default='HEAD')
    p.add_argument('--tasks',default='tasks')
    p.add_argument('--replay',action='store_true')
    args=p.parse_args()
    os.umask(0o077)
    report=scan(args.repo,args.ref,args.tasks,args.profile)
    if args.replay:
        if args.tasks!='tasks':
            raise ValueError('Current adapters support the canonical tasks directory')
        with tempfile.TemporaryDirectory() as temp:
            report['pairs']=replay(report,args.repo,Path(temp))
    pairs=report.get('pairs',[])
    mapped=report['tasks']
    summary={'attempts':report['attempts'],'changed_tasks':sum(bool(t['changed']) for t in mapped),
             'eligible':sum(t['attempts'] for t in mapped if t['route']=='ready'),
             'paired':sum(r['status']=='paired' for r in pairs),
             'gained':sum(r['delta']==1 for r in pairs),'lost':sum(r['delta']==-1 for r in pairs)}
    summary['unpaired']=len(pairs)-summary['paired']
    report['summary']=summary
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2)+'\n')
    print(summary)
    if os.getenv('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'],'a') as out:
            for k,v in summary.items():
                print(f'{k}={v}',file=out)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as out:
            print(f"## {args.profile} · {report['commit'][:10]}\n",file=out)
            print(f"{summary['eligible']} attempts match replay adapters. {summary['paired']} paired, {summary['gained']} gained, {summary['lost']} lost, {summary['unpaired']} unresolved in runs.\n",file=out)
            if not args.replay:
                print('Scan only. No scores were recomputed.\n',file=out)
            if pairs:
                print('| Task | Paired | Gained | Lost | Excluded |\n|---|---:|---:|---:|---:|',file=out)
                for t in mapped:
                    cases=[r for r in pairs if r['task']==t['task']]
                    if not cases:
                        continue
                    complete=sum(r['status']=='paired' for r in cases)
                    gains=sum(r['delta']==1 for r in cases)
                    losses=sum(r['delta']==-1 for r in cases)
                    print(f"| {t['task']} | {complete} | {gains} | {losses} | {len(cases)-complete} |",file=out)
                print('\n### Grader revisions\n',file=out)
            print('| Task | Files changed | Attempts | Route |\n|---|---:|---:|---|',file=out)
            for t in mapped:
                if t['changed']:
                    print(f"| {t['task']} | {len(t['changed'])} | {t['attempts']} | {t['route']} |",file=out)


if __name__=='__main__':
    main()
