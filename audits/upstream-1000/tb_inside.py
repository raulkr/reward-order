"""In-container helper. Only the pinned, offline task launchers run."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOTS = ('app','workspace','shared','var/lib/intrastat-runtime','audit','logs','tests','tmp')


def grade(source, inputs):
    os.chdir('/')
    for folder in ROOTS:
        for p in Path('/'+folder).iterdir():
            if not p.is_symlink() and p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
    shutil.copytree(source, '/tests', dirs_exist_ok=True)
    for name, encoded in inputs.items():
        target = Path('/')/name
        assert '..' not in target.parts and any(name.startswith(d+'/') for d in ROOTS[:5])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(encoded, validate=True))
    for p in ('/app/output','/app/data','/logs/verifier'):
        Path(p).mkdir(parents=True, exist_ok=True)
    try:
        child = subprocess.run(['bash','/tests/test.sh'], cwd='/app', stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=330)
    except subprocess.TimeoutExpired:
        return {'score':None, 'issue':'timeout'}
    log = child.stdout.decode('utf-8',errors='replace')
    dst = Path('/logs/verifier')
    txt,js,ctrf = (dst/n for n in ['reward.txt','reward.json','ctrf.json'])
    value = None
    issue = ''
    try:
        if txt.is_file():
            value = float(txt.read_text().strip())
        if js.is_file():
            o = json.loads(js.read_text())
            second = o.get('reward') if isinstance(o,dict) else None
            if second is not None:
                if value is not None and value != float(second):
                    issue = 'reward-conflict'
                value = float(second)
    except (ValueError,TypeError):
        issue = 'invalid-reward'
    failures = []
    checks = None
    try:
        if ctrf.is_file():
            tests = json.loads(ctrf.read_text())['results']['tests']
            checks = len(tests)
            failures = [k['name'] for k in tests if k['status'].lower() in ('failed','error')]
            if any(k['status'].lower()=='error' for k in tests):
                issue = 'test-error'
    except (ValueError,KeyError,TypeError):
        issue = 'unreadable-ctrf'
    if value not in (0,1):
        issue = issue or 'no-binary-reward'
    if any(x in log for x in ('ModuleNotFoundError:', 'command not found','ERROR collecting ', 'unrecognized arguments:', 'INTERNALERROR>')):
        issue = 'setup'
    # Both the pytest launchers and some of the new verifiers exit 1 on graded failures.
    reported_failure = (child.returncode == 1 and value == 0 and (failures or 'all_or_nothing_reward' in log))
    if child.returncode != 0 and not reported_failure:
        issue = issue or 'launcher'
    if 'Traceback (most recent call last)' in log and not checks:
        issue = issue or 'traceback'
    signature = hashlib.sha256(json.dumps(sorted(failures)).encode()).hexdigest() if failures else ''
    return {'score':int(value) if not issue else None,'exit':child.returncode,
            'issue':issue,'checks':checks,'failed':len(failures) if checks is not None else None,
            'failure_signature':signature,'_log':log[-2400:], '_names':failures[:12]}


if __name__=='__main__':
    os.symlink('/usr/local','/opt/intrastat-verifier-venv')
    for line in sys.stdin.buffer:
        pair = json.loads(line)
        result = {stage:grade('/'+stage,pair['inputs']) for stage in ('base','head')}
        print(json.dumps({'trial':pair['trial'],**result}),flush=True)
