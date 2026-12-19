"""Execute one Harbor trial per labeled artifact using the real task verifier."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from time import time_ns

ROOT = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', type=Path)
    parser.add_argument('--task-dir', type=Path)
    parser.add_argument('--out', type=Path, default=Path('observed.json'))
    parser.add_argument('-j', type=int, default=2)
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    task = args.task_dir or ROOT/'tasks'/spec['task']
    jobs = Path('jobs').resolve()
    prefix = f'controls-{time_ns()}'
    def run(item):
        index, key = item
        name = f'{prefix}-{index}'
        env = dict(os.environ, REPLAY_ID=key, REPLAY_SPEC=str(args.spec.resolve()),
                   PYTHONPATH=str(ROOT) + os.pathsep + os.getenv('PYTHONPATH',''))
        subprocess.run(['harbor','run','-p',str(task.resolve()),'-a','replay:Replay',
                        '--job-name',name,'-o',str(jobs)],env=env,check=True)
        files = list((jobs/name).glob('*/result.json'))
        if len(files) != 1:
            raise RuntimeError(f'{key}: expected one trial')
        trial = json.loads(files[0].read_text())
        if trial.get('exception_info') or trial.get('reward_valid') is False:
            raise RuntimeError(f'{key}: trial error, see {files[0]}')
        return key, trial['verifier_result']['rewards']['reward']
    with ThreadPoolExecutor(max_workers=args.j) as pool:
        values = dict(pool.map(run, enumerate(spec['cases'])))
    args.out.write_text(json.dumps(values, indent=2)+'\n')
    return subprocess.call([sys.executable,str(ROOT/'reward_order.py'),str(args.spec),str(args.out)])

if __name__ == '__main__':
    raise SystemExit(main())
