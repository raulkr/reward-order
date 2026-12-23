"""Audit Enterprise-Bench v2 task-to-git mapping. No model calls, execution or regrading."""
import argparse
import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path
from urllib.request import Request, urlopen

BASE = 'f422576c09422047aa8b95cc9de2efe6502c64fd'
HEAD = 'caaa5e633c8c2d9dfd346a339fe7f62a949754b8'
PACKAGE = 'l1-l2-bench-2.0'
DIGEST = 'sha256:cdb081e4ed1c8369027b2942a49c64c338216e015b8ebcb1c2ac985c8e651df1'
API = 'https://api.harborframework.com/functions/v1/api/v1/packages/Enterprise-Bench'
VERSION = '2026-12-07.websocket-trial-summary-relay-url-leaderboards'


def check(test, why):
    if not test:
        raise ValueError(why)


def manifest(cache, name, digest):
    check(re.fullmatch(r'[a-z0-9.-]+', name) and re.fullmatch('sha256:[a-f0-9]{64}', digest), 'Bad identifier')
    cache.mkdir(parents=True, exist_ok=True)
    saved = cache/(name+'-'+digest[7:]+'.json')
    if not saved.is_file():
        req = Request(f'{API}/{name}/versions/{digest}/manifest', headers={'Harbor-API-Version':VERSION})
        with urlopen(req, timeout=75) as response:
            data = response.read(2_000_000)
        obj = json.loads(data)
        check(obj['visibility']=='public' and 'sha256:'+obj['content_hash']==digest, 'Unexpected manifest')
        saved.write_bytes(data)
    obj = json.loads(saved.read_bytes())
    check(obj['visibility']=='public' and 'sha256:'+obj['content_hash']==digest, 'Unexpected cached manifest')
    return obj


def audit(repo, cache):
    def git(*args):
        return subprocess.check_output(['git','-C',str(repo), *args])
    def tasks(commit):
        source = tomllib.loads(git('show',commit+':dataset.toml').decode())
        return {task['name'].split('/')[-1]:task['digest'] for task in source['tasks']}
    data = manifest(cache, PACKAGE, DIGEST)
    base, head = tasks(BASE), tasks(HEAD)
    check(base == {q['task_name']:'sha256:'+q['content_hash'] for q in data['tasks']},'Dataset manifest mismatch')
    check(base.keys()==head.keys(), 'Task list changed')
    results = []
    for name,digest in sorted(base.items()):
        task = manifest(cache, name, digest)
        root='tasks/'+name+'/'
        files = {q['path']:q['content_hash'] for q in task['files']}
        check({root+f for f in files}==set(git('ls-tree','-r','--name-only',BASE,root).decode().splitlines()), 'Manifest file set')
        for f,expected in files.items():
            check(hashlib.sha256(git('show',BASE+':'+root+f)).hexdigest()==expected, f'{name}/{f} mismatch')
        changed = git('diff','--name-only',BASE,HEAD,'--',root).decode().splitlines()
        check(bool(changed)==(digest!=head[name]),'Digest/file changes disagree')
        results.append({'task':name,'digest':digest,'updated_digest':head[name],'matched_files':len(files),
                        'changed_files':[{'path':f,'original':files[f.removeprefix(root)],'updated':hashlib.sha256(git('show',HEAD+':'+f)).hexdigest()} for f in changed]})
    return {'repo':'devrev/enterprise-bench','base':BASE,'head':HEAD,'dataset_digest':DIGEST,'tasks':results}


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('repo',type=Path)
    args.add_argument('cache',type=Path)
    args.add_argument('output',type=Path)
    a=args.parse_args()
    result=audit(a.repo,a.cache)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print('verified', len(result['tasks']), 'changed', [t['task'] for t in result['tasks'] if t['changed_files']])
