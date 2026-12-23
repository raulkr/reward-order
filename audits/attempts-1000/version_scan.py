"""Exploratory comparison of archived DuckDB verifier sources to a fixed git commit.

Use Python 3.12. Supply directories of unpacked Harbor tasks, a git checkout of
Snowflake-Labs/data-eng-bench with the pinned commit and a file path for output.
Only the test_outputs.py files are compared. Files are read as text.
"""
import argparse
from collections import Counter
import difflib
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

COMMIT = '74d4bcd4192e1959754f683841f9f602b8bc86e1'
FILE = 'tests/test_outputs.py'
HOST = {
    "-host=os.environ.get('SNOWFLAKE_HOST') or None,",
    "+**({'host': os.environ['SNOWFLAKE_HOST']} if os.environ.get('SNOWFLAKE_HOST') else {}),",
}


def classify(old, new):
    groups = Counter()
    lines = difflib.unified_diff(old.decode().splitlines(), new.decode().splitlines(), n=0)
    for line in lines:
        if not line.startswith(('+', '-')) or line.startswith(('+++', '---')):
            continue
        compact = line[0] + line[1:].strip()
        if compact in HOST:
            groups['host'] += 1
        elif re.fullmatch(r"(?:-schema='[A-Za-z_]+'|\+schema='main'),", compact):
            groups['schema'] += 1
        else:
            groups['other'] += 1
    return dict(groups)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('hub', type=Path)
    p.add_argument('repo', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--roster', type=Path, default=Path(__file__).with_name('roster.json'))
    p.add_argument('--manifests', type=Path, help='optional folder of public <task>.json Hub manifests')
    args = p.parse_args()
    sample = json.loads(args.roster.read_text())
    scope = {(r['task'], r['digest']) for r in sample if r['benchmark'] == 'data-eng-bench'}
    checks = []
    for task, digest in sorted(scope):
        if not re.fullmatch('[a-z0-9-]+', task):
            raise ValueError('Unexpected task name')
        src = (args.hub/task/FILE).read_bytes()
        old_hash = sha256(src).hexdigest()
        if args.manifests:
            meta = json.loads((args.manifests/(task+'.json')).read_text())
            target, = [f['content_hash'] for f in meta['files'] if f['path'] == FILE]
            if digest != 'sha256:'+meta['content_hash'] or target != old_hash:
                raise ValueError(f'Unverified source for {task}')
        new = subprocess.check_output(['git', '-C', str(args.repo), 'show',
                                       f'{COMMIT}:tasks/{task}/{FILE}'])
        checks.append({'task': task, 'digest': digest, 'hub_sha256': old_hash,
                       'git_sha256': sha256(new).hexdigest(), 'line_counts': classify(src, new)})
    result = {'commit': COMMIT, 'file': FILE, 'tasks': checks}
    args.out.write_text(json.dumps(result, indent=2)+'\n')
    print('Compared', len(checks), 'different', sum(t['hub_sha256'] != t['git_sha256'] for t in checks),
          'outside filter', [t['task'] for t in checks if t['line_counts'].get('other')])


if __name__ == '__main__':
    main()
