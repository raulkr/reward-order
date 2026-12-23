"""Verify a Terminal-Bench 2.1 control against published Harbor manifests and Git objects.

Run with Python 3.10+, Git and curl. No benchmark code is executed.
    git clone --no-checkout https://github.com/harbor-framework/terminal-bench-2-1.git tb21
    python3 tb21_verify.py tb21

An optional --manifests DIR reads previously downloaded Hub manifest files.
An optional --output FILE saves the recomputed comparison.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


PIN = '12b7565679ce5006230b820666353673a133db93'
ROOT = Path(__file__).resolve().parent
API = 'https://api.harborframework.com/functions/v1/api/v1/packages/terminal-bench'
VERSION = '2026-12-07.websocket-trial-summary-relay-url-leaderboards'


def manifest(row, cache):
    name, digest = row['task'], row['digest']
    if not re.fullmatch('[a-z0-9-]+', name) or not re.fullmatch('sha256:[0-9a-f]{64}', digest):
        raise ValueError('Malformed task or digest')
    if cache:
        raw = (cache / f'{name}.json').read_bytes()
    else:
        raw = subprocess.check_output([
            'curl', '-q', '-fsS', '--proto', '=https', '--retry', '3', '--max-time', '45',
            '--max-filesize', '5000000', '-H', 'Harbor-API-Version: '+VERSION,
            f'{API}/{name}/versions/{digest}/manifest'
        ])
    meta = json.loads(raw)
    if (meta['organization_name'] != 'terminal-bench' or meta['task_name'] != name
            or meta['visibility'] != 'public' or 'sha256:'+meta['content_hash'] != digest):
        raise ValueError(f'Manifest mismatch for {name}')
    files = [t for t in meta['files'] if t['path'].startswith('tests/')]
    hub = {t['path']: t['content_hash'] for t in files}
    if not hub or len(hub) != len(files):
        raise ValueError(f'Missing or repeated grader paths for {name}')
    return dict(task=name, digest=digest, version=meta['version'], hub=hub)


def github(repo, rows):
    """Compare the committed objects. Ignore working copies, checkout filters and untracked files."""
    base = ['git', '-C', str(repo)]
    roots = ['tasks/'+r['task']+'/tests/' for r in rows]
    tree = subprocess.check_output(base + ['ls-tree', '-rz', PIN, '--', *roots])
    indexed = {}
    for item in tree.split(b'\0'):
        if not item:
            continue
        details, path = item.decode().split('\t', 1)
        mode, kind, oid = details.split()
        if mode not in ('100644', '100755') or kind != 'blob':
            raise ValueError(f'Unsupported file type for {path}')
        indexed[path] = oid
    query = ''.join(oid+'\n' for oid in indexed.values()).encode()
    blobs = subprocess.check_output(base + ['cat-file', '--batch'], input=query)
    offset = 0
    results = {r['task']: {} for r in rows}
    for path, oid in indexed.items():
        head = blobs.index(b'\n', offset)
        actual, kind, size = blobs[offset:head].decode().split()
        start, end = head+1, head+1+int(size)
        if oid != actual or kind != 'blob' or blobs[end:end+1] != b'\n':
            raise ValueError(f'Cannot read {path} at {PIN}')
        _, task, filename = path.split('/', 2)
        results[task][filename] = sha256(blobs[start:end]).hexdigest()
        offset = end+1
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path)
    parser.add_argument('--manifests', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    expected = json.loads((ROOT/'tb21_scan.json').read_text())
    if len({r['task'] for r in expected}) != len(expected):
        raise ValueError('Duplicate tasks in the control set')
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda r: manifest(r, args.manifests), expected))
    files = github(args.repo, rows)
    for row in rows:
        hub, git = row['hub'], files[row['task']]
        row.update(git=git, changes=sorted(
            p for p in set(hub) | set(git) if hub.get(p) != git.get(p)))
    if args.output:
        args.output.write_text(json.dumps(rows, indent=2)+'\n')
    if rows != expected:
        raise ValueError('Recomputed comparison differs from published snapshot')
    print(len(rows), 'tasks,', sum(len(r['hub']) for r in rows), 'Hub files,',
          sum(bool(r['changes']) for r in rows), 'changed test trees')


if __name__ == '__main__':
    main()
