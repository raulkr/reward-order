"""Download the three pinned public task files into a fresh private directory."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tarfile
from urllib.parse import urlsplit

from monthly_replay import TASK, DIGEST, TASK_HASHES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='parent of the new task directory')
    parser.add_argument('--audit', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    os.umask(0o077)
    sys.path.insert(0, str((args.audit.parent/'harbor-repairs/reasoning').resolve()))
    from fetch_gym import API, get, manifest
    meta = manifest('snowflake-labs/' + TASK, DIGEST.removeprefix('sha256:'))
    files = {entry['path']: entry['content_hash'] for entry in meta['files']}
    if not TASK_HASHES.items() <= files.items():
        raise ValueError('Unexpected public task manifest')
    transfer = json.loads(get(f"{API}/versions/{meta['id']}/archive", api=True))
    addr = urlsplit(transfer['url'])
    if (addr.scheme != 'https' or transfer['method'] != 'GET'
            or not (addr.hostname or '').endswith(('.supabase.co', '.harborframework.com'))):
        raise ValueError('Unexpected storage host')
    dst = args.out/TASK
    dst.mkdir(exist_ok=False, parents=True)
    with tarfile.open(fileobj=BytesIO(get(transfer['url'])), mode='r:gz') as tf:
        for name, expected in TASK_HASHES.items():
            member, = [item for item in tf.getmembers() if item.name == name]
            if not member.isfile() or member.size > 2_000_000:
                raise ValueError('Unexpected task file')
            raw = tf.extractfile(member).read()
            if sha256(raw).hexdigest() != expected:
                raise ValueError(f'Hash mismatch for {name}')
            path = dst/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            path.chmod(0o644)
    print(dst)


if __name__ == '__main__':
    main()
