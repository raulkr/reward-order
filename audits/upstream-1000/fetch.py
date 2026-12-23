"""Fetch frozen public Harbor attempts without exposing signed archive links."""
import argparse
import concurrent.futures as cf
import json
import os
from pathlib import Path
import sys
import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'attempts-1000'))
import importlib.util
spec = importlib.util.spec_from_file_location('archive_fetcher', HERE.parent/'attempts-1000/fetch.py')
old_fetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old_fetch)
old_fetch.CAP = 600 << 20

def fetch_rows(rows, dest, workers=4):
    os.umask(0o077)
    dest.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120,follow_redirects=False) as client, cf.ThreadPoolExecutor(workers) as pool:
        jobs=[pool.submit(old_fetch.download,client,dest,r['trial']) for r in rows]
        count=sum(int(j.result()) for j in cf.as_completed(jobs))
        print(f'{count} of {len(rows)} archives available', flush=True)
        if count!=len(rows):
            raise RuntimeError('Missing archives, rerun to resume')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw',type=Path)
    p.add_argument('--workers',type=int,choices=range(1,11),default=4)
    p.add_argument('--task')
    a=p.parse_args()
    rows=json.loads((HERE/'roster.json').read_text())
    assert len(rows)==len({r['trial'] for r in rows})==1000
    fetch_rows([r for r in rows if not a.task or r['task']==a.task],a.raw,a.workers)
