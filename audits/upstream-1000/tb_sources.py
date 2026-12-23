"""Fetch a private cache of published Terminal-Bench verifiers. Never run their code.

python3 tb_sources.py /private/tb4 --report /private/comparison.json
Use --offline to validate a previously downloaded cache.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import tarfile
import time
from urllib.parse import urlsplit
from uuid import UUID

import httpx

VERSIONS = {
    '4.0.0': ('452bf305c6daa62fc59061d22133a7cbc7c1572e',
              '39d9f44b40420cde8fdcc087579c0d72a7e14fa3656d603c3f0d22fb35e27732'),
    '4.1.0': ('4070d6cef56a7d20cb5dc98d5e10ada88a6b9440',
              '5881c1b1c74a96f07baef00a7c869e09802704bc0dc912c870e7acccc11440da'),
}
TASKS = sorted('''music-harmony heat-pump-warranty sound-change-cascade
telecom-entity-resolution fin-saccr-rwa photonic-waveguide-routing
satb-audio-transcription legacy-utility-triage intrastat-meldung production-planning'''.split())
HUB = 'https://api.harborframework.com/functions/v1/api/v1/packages/'
GIT = 'https://api.github.com/repos/harbor-framework/terminal-bench/git/trees/'
VERSION = '2026-12-07.websocket-trial-summary-relay-url-leaderboards'
LIMIT = 40 << 20


def check(test, label):
    if not test:
        raise ValueError(label)


def fetch(client, url, headers=None):
    for attempt in range(4):
        try:
            with client.stream('GET', url, headers=headers) as r:
                r.raise_for_status()
                data = bytearray()
                for chunk in r.iter_bytes():
                    data += chunk
                    check(len(data) <= LIMIT, 'Too much data')
                return bytes(data)
        except httpx.HTTPError:
            if attempt == 3:
                raise RuntimeError('Download failed from ' + str(urlsplit(url).hostname)) from None
            time.sleep(2**attempt)


def compare(folder, offline):
    folder.mkdir(parents=True, exist_ok=True)
    version_header = {'Harbor-API-Version': VERSION}

    def cached(name, url):
        path = folder / (name + '.json')
        if not path.is_file():
            check(not offline, 'Missing ' + name)
            data = fetch(client, url, version_header if url.startswith(HUB) else {})
            path.write_bytes(data)
        return json.loads(path.read_bytes())

    def get_task(task):
        entry = tasks[task]
        stem = version + '-' + task
        digest = entry['content_hash']
        info = cached(stem, f'{HUB}terminal-bench/{task}/versions/sha256:{digest}/manifest')
        check(info['organization_name'] == 'terminal-bench' and info['task_name'] == task
              and info['visibility'] == 'public' and info['content_hash'] == digest
              and info['id'] == entry['task_version_id'], 'Task manifest mismatch')
        prefix = f'tasks/{task}/'
        expected = {k[len(prefix):]: oid for k, oid in tree.items()
                    if k == prefix + 'instruction.md' or k.startswith(prefix + 'tests/')}
        local = {f['path']: f['content_hash'] for f in info['files']
                 if f['path'] == 'instruction.md' or f['path'].startswith('tests/')}
        check(set(local) == set(expected) and 'tests/test.sh' in local, stem + ' names')
        base = folder/'files'/stem
        for name in local:
            rel = PurePosixPath(name)
            check(not rel.is_absolute() and '..' not in rel.parts and '\\' not in name
                  and str(rel) == name, 'Invalid path')
        if not all((base/n).is_file() for n in local):
            check(not offline, 'Need archive for ' + stem)
            transfer = json.loads(fetch(client, f"{HUB}versions/{UUID(info['id'])}/archive", version_header))
            url = urlsplit(transfer['url'])
            check(url.scheme == 'https' and transfer['method'] == 'GET'
                  and (url.hostname or '').endswith(('.supabase.co', '.harborframework.com')), 'Storage host')
            with tarfile.open(fileobj=BytesIO(fetch(client, transfer['url'])), mode='r:gz') as tf:
                for name, target in local.items():
                    member, = [m for m in tf.getmembers() if m.name == name]
                    check(member.isfile() and member.size <= LIMIT, name)
                    content = tf.extractfile(member).read()
                    check(sha256(content).hexdigest() == target, name + ' Hub hash')
                    dest = base/name
                    dest.parent.mkdir(exist_ok=True, parents=True)
                    dest.write_bytes(content)
        found = {p.relative_to(base).as_posix() for p in (base/'tests').rglob('*') if p.is_file()}
        check(found == set(local) - {'instruction.md'}, stem + ' unexpected local files')
        items = {}
        for name in sorted(local):
            buf = (base/name).read_bytes()
            oid = sha1(b'blob ' + str(len(buf)).encode() + b'\x00' + buf).hexdigest()
            check(oid == expected[name] and sha256(buf).hexdigest() == local[name],
                  stem + ' ' + name + ' differs between Hub and GitHub')
            items[name] = {'sha256':local[name], 'git_blob':oid}
        return task, {'digest':'sha256:'+digest, 'version':info['version'], 'files':items}

    report = {'repository':'harbor-framework/terminal-bench','sources':{},'changes':{}}
    with httpx.Client(timeout=50, follow_redirects=False) as client, ThreadPoolExecutor(4) as pool:
        for version,(commit,digest) in VERSIONS.items():
            git = cached('tree'+version, GIT+commit+'?recursive=1')
            check(git['sha'] == commit and not git['truncated'], 'Missing Git tree entries')
            tree = {f['path']:f['sha'] for f in git['tree'] if f['type']=='blob'}
            dataset = cached('t'+version, f'{HUB}terminal-bench/terminal-bench/versions/sha256:{digest}/manifest')
            check(dataset['content_hash']==digest
                  and dataset['visibility']=='public', 'Unexpected dataset')
            tasks = {r['task_name']:r for r in dataset['tasks']}
            report['sources'][version] = {'commit':commit, 'digest':'sha256:'+digest,
                                          'hub_version':dataset['version'],
                                          'tasks':dict(pool.map(get_task,TASKS))}
    for name in TASKS:
        a,b = (report['sources'][v]['tasks'][name]['files'] for v in VERSIONS)
        check(a['instruction.md']==b['instruction.md'], name+' task text changed')
        report['changes'][name] = sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
    return report


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--offline',action='store_true')
    p.add_argument('--report',type=Path)
    args = p.parse_args()
    os.umask(0o077)
    result = compare(args.folder,args.offline)
    dest = args.report or args.folder/'tb_sources.json'
    dest.write_text(json.dumps(result,indent=2)+'\n')
    print('Verified',sum(len(t['files']) for v in result['sources'].values() for t in v['tasks'].values()),
          'file versions,',sum(bool(d) for d in result['changes'].values()),'changed grader trees')
