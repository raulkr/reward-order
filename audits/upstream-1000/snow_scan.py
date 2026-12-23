"""Compare Snowflake Harbor task releases against a single Git commit, without executing grader code.

Usage: python snow_scan.py /private/sources [--repo /path/to/data-eng-bench] [--ref HEAD]
Omitting --ref selects the published audit revision. HEAD selects the supplied
checkout's HEAD or fetches the latest upstream HEAD in a temporary bare repo.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlsplit
from uuid import UUID

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'attempts-1000'))
sys.path.insert(0, str(HERE.parent / 'harbor-repairs' / 'reasoning'))
from version_scan import classify
from fetch_gym import API, get, manifest

REPO = 'https://github.com/Snowflake-Labs/data-eng-bench.git'
PIN = json.loads((HERE/'snow_pins.json').read_text())
LIMIT = 2_000_000


def check(test, detail):
    if not test:
        raise ValueError(detail)


def safe(path):
    check(re.fullmatch(r'tests/[A-Za-z0-9_./-]+', path)
          and not {'', '.', '..'}.intersection(path.split('/')), 'Bad source path')
    return path


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])


def revision(repo, ref, temp):
    check(ref == 'HEAD' or re.fullmatch('[0-9a-f]{40}', ref), 'Expected HEAD or full commit SHA')
    if repo is None:
        repo = Path(temp)
        git(repo, 'init', '--bare', '-q')
        git(repo, 'fetch', '-q', '--no-tags', '--depth=1', REPO, ref)
        revision_name = 'FETCH_HEAD'
    else:
        revision_name = ref
    commit = git(repo, 'rev-parse', '--verify', revision_name+'^{commit}').decode().strip()
    check(ref == 'HEAD' or commit == ref, 'Commit did not match')
    return repo, commit


def hub_files(task, digest):
    info = manifest('snowflake-labs/'+task, digest.removeprefix('sha256:'))
    expected = {safe(f['path']): f['content_hash'] for f in info['files'] if f['path'].startswith('tests/')}
    check(expected, 'No test directory')
    link = json.loads(get(f"{API}/versions/{UUID(info['id'])}/archive", api=True))
    url = urlsplit(link['url'])
    check(url.scheme == 'https' and link['method'] == 'GET'
          and (url.hostname or '').endswith(('.supabase.co', '.harborframework.com')),
          'Unexpected storage endpoint')
    output = {}
    with tarfile.open(fileobj=BytesIO(get(link['url'])), mode='r:gz') as tf:
        for name, checksum in expected.items():
            member, = [f for f in tf.getmembers() if f.name == name]
            check(member.isfile() and member.size <= LIMIT, 'Invalid test file')
            data = tf.extractfile(member).read()
            check(sha256(data).hexdigest() == checksum, 'Wrong archived test bytes')
            output[name] = data
    return output


def upstream_files(repo, commit, task):
    output = {}
    root = f'tasks/{task}/'
    for row in git(repo, 'ls-tree', '-r', commit, root+'tests/').decode().splitlines():
        meta, path = row.split('\t',1)
        mode, kind, blob = meta.split()
        check(kind=='blob' and mode in ('100644','100755') and path.startswith(root), 'Unexpected test entry')
        check(int(git(repo,'cat-file','-s',blob)) <= LIMIT, 'Oversize verifier')
        output[safe(path[len(root):])] = git(repo,'cat-file','blob',blob)
    return output


def compare(task, digest, trials, old, new):
    changed = {}
    for name in sorted(old.keys() | new.keys()):
        if name not in old or name not in new:
            changed[name] = {'added' if name in new else 'removed': 1}
        elif old[name] != new[name]:
            if name == 'tests/test_outputs.py':
                # This is a DuckDB-only comparison. Two known Snowflake-only
                # connection expressions are tracked separately from other edits.
                changes = classify(old[name],new[name])
                changed[name] = changes or {'other':1}
            else:
                changed[name] = {'other':1}
    candidate = any(set(v)-{'host','schema'} for v in changed.values())
    def hashes(files):
        return {k:sha256(v).hexdigest() for k,v in sorted(files.items())}
    return dict(task=task,digest=digest,trials=trials,archive=hashes(old),upstream=hashes(new),
                changes=changed,candidate=candidate)


def scan(rows, repo, commit, folder):
    selected = [r for r in rows if r['benchmark']=='data-eng-bench']
    scope = sorted(set((r['task'],r['digest']) for r in selected))
    check(len(scope) == len({t for t,d in scope}) == 39 and len(selected)==234,'Unexpected cohort')
    def inspect(item):
        task, digest = item
        check(re.fullmatch(r'[a-z0-9-]+',task) and re.fullmatch(r'sha256:[0-9a-f]{64}',digest),
              'Unexpected task identifier')
        old = hub_files(task,digest)
        new = upstream_files(repo,commit,task)
        for side, files in [('archive',old),('upstream',new)]:
            for name, data in files.items():
                path = folder/side/task/name
                path.parent.mkdir(exist_ok=True,parents=True)
                path.parent.chmod(0o755)
                with path.open('xb') as f:
                    f.write(data)
                path.chmod(0o644)
        return compare(task,digest,sum(r['task']==task for r in selected),old,new)
    with ThreadPoolExecutor(4) as pool:
        tasks = list(pool.map(inspect,scope))
    candidates = [t['task'] for t in tasks if t['candidate']]
    result = dict(repository=REPO,commit=commit,tasks=tasks,candidates=candidates,
                  trials=sum(t['trials'] for t in tasks),
                  candidate_trials=sum(t['trials'] for t in tasks if t['candidate']))
    if commit == PIN['commit']:
        check(set(candidates)==set(PIN['tasks']),'Pinned candidates differ')
        for t in tasks:
            if t['candidate']:
                check(all(t[k]==v for k,v in PIN['tasks'][t['task']].items()), 'Unexpected pinned files')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sources',type=Path,help='fresh private output directory')
    p.add_argument('--repo',type=Path)
    p.add_argument('--ref',default=PIN['commit'])
    args=p.parse_args()
    os.umask(0o077)
    args.sources.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        repo, commit = revision(args.repo,args.ref,temp)
        record = scan(json.loads((HERE/'roster.json').read_text()),repo,commit,args.sources)
    (args.sources/'snow_scan.json').write_text(json.dumps(record,indent=2)+'\n')
    print(commit,len(record['tasks']),'tasks',record['candidate_trials'],'replay candidates',record['candidates'])


if __name__=='__main__':
    main()
