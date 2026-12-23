"""Fetch pinned verifiers and their manifests for the optional 50-file comparison."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID
import argparse
import json
import os
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'harbor-repairs/reasoning'))
from fetch_gym import API, get, manifest


def download(row, dest):
    name = row['task']
    if not re.fullmatch(r'[a-z0-9-]+', name):
        raise ValueError('Unknown task')
    path = dest/'tasks'/name/'tests/test_outputs.py'
    stamp = dest/'manifests'/(name+'.json')
    if path.is_file() and stamp.is_file() and sha256(path.read_bytes()).hexdigest()==row['hub_sha256']:
        return
    meta = manifest('snowflake-labs/'+name, row['digest'].removeprefix('sha256:'))
    expected, = [f['content_hash'] for f in meta['files'] if f['path']=='tests/test_outputs.py']
    if expected != row['hub_sha256']:
        raise ValueError('Verifier changed')
    transfer = json.loads(get(f"{API}/versions/{UUID(meta['id'])}/archive", api=True))
    addr = urlsplit(transfer['url'])
    if (addr.scheme!='https' or transfer['method']!='GET' or
            not (addr.hostname or '').endswith(('.supabase.co','.harborframework.com'))):
        raise ValueError('Unexpected storage host')
    with tarfile.open(fileobj=BytesIO(get(transfer['url'])), mode='r:gz') as tf:
        member, = [m for m in tf.getmembers() if m.name=='tests/test_outputs.py']
        if not member.isfile() or member.size > 2_000_000:
            raise ValueError('Unexpected verifier')
        raw = tf.extractfile(member).read()
        if sha256(raw).hexdigest() != expected:
            raise ValueError('Unverified grader')
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps(meta))
    path.write_bytes(raw)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest',type=Path)
    folder=parser.parse_args().dest
    os.umask(0o077)
    (folder/'manifests').mkdir(parents=True,exist_ok=True)
    rows=json.loads((HERE/'version_scan.json').read_text())['tasks']
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda x:download(x,folder), rows))
    print('Verified',len(rows),'sources.')
