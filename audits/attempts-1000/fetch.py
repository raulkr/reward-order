"""Copy anonymous Harbor Hub trial archives to a private cache. No archive code runs."""
import argparse
import concurrent.futures as futures
import json
import os
from pathlib import Path
from uuid import UUID
import time
from urllib.parse import urlsplit
import httpx

HERE = Path(__file__).resolve().parent
API = 'https://api.harborframework.com/functions/v1/api/v1/trials'
VERSION = '2026-12-07.websocket-trial-summary-relay-url-leaderboards'
CAP = 128 << 20


def download(client, folder, uid):
    uid = str(UUID(uid))
    path = folder / (uid + '.tgz')
    if path.is_file():
        return True
    tmp = path.with_suffix('.part')
    for retry in range(4):
        try:
            r = client.get(f'{API}/{uid}/artifacts', params={'artifact_type':'archive'},
                           headers={'Harbor-API-Version': VERSION})
            r.raise_for_status()
            meta = r.json()
            addr = urlsplit(meta['url'])
            if (addr.scheme != 'https' or not addr.hostname or
                    not addr.hostname.endswith(('.supabase.co', '.harborframework.com'))):
                raise ValueError('Unexpected storage host')
            with client.stream('GET', meta['url'], headers=meta.get('headers') or {}) as res:
                res.raise_for_status()
                with tmp.open('wb') as out:
                    for chunk in res.iter_bytes():
                        if out.tell() + len(chunk) > CAP:
                            raise ValueError('Too large')
                        out.write(chunk)
            tmp.replace(path)
            return True
        except (httpx.HTTPError, KeyError, ValueError) as error:
            tmp.unlink(missing_ok=True)
            if retry == 3:
                print(uid, type(error).__name__, flush=True)
                return False
            time.sleep(2 ** (retry + 1))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--workers', type=int, default=4, choices=range(1, 11))
    args = parser.parse_args()
    os.umask(0o077)
    args.folder.mkdir(parents=True, exist_ok=True)
    roster = json.loads((HERE/'roster.json').read_text())
    assert len(roster) == len({r['trial'] for r in roster}) == 1000
    count = 0
    with httpx.Client(timeout=75, follow_redirects=False) as client, futures.ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(download, client, args.folder, row['trial']) for row in roster]
        for i, job in enumerate(futures.as_completed(jobs), 1):
            count += int(job.result())
            if i % 50 == 0:
                print(i, 'processed,', count, 'available', flush=True)
    raise SystemExit(int(count != len(roster)))
