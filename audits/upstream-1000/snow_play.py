"""Replay 18 real Data Engineering Bench projects in fresh no-network containers.

Run with Python 3.12 and the pinned Linux ARM64 image already pulled. Only
the controlled Docker processes run the untrusted projects and comparators.
Use a disposable isolated host. Archive, project and log files stay private.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from types import SimpleNamespace
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ADAPTERS = HERE.parent / 'replay-84'
sys.path.insert(0, str(ADAPTERS))
import grade
import data_agent
import recover_jitto

PINS = json.loads((HERE/'snow_pins.json').read_text())
CART = 'dbt-cart-abandonment-recovery'
FIFO = 'fifo-inventory-cogs'
LAYERS = ('archive', 'upstream')
ERROR = "NameError: name 'final_score' is not defined"

# This verifier reads previously materialized models. Use the seven required
# model names in every run, without passing through recorded shell commands.
PREBUILD = """
import runpy
inside = runpy.run_path('/inside.py')
inside['PREBUILD']['fifo-inventory-cogs'] = [
    'stg_fifo_transactions', 'int_receipt_layers', 'int_pick_consumption',
    'int_fifo_allocation', 'fifo_cogs_monthly', 'ending_inventory_valuation',
    'inventory_turnover_analysis',
]
inside['main']()
"""


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def validate_sources(base):
    for task, pin in PINS['tasks'].items():
        for side in LAYERS:
            root = base / side / task
            files = {p.relative_to(root).as_posix(): digest(p) for p in (root/'tests').rglob('*')
                     if p.is_file() and not p.is_symlink()}
            if files != pin[side] or any(p.is_symlink() for p in root.rglob('*')):
                raise ValueError(f'Check {task} {side} source files')
        if pin['archive']['tests/test.sh'] != pin['upstream']['tests/test.sh']:
            raise ValueError('Unexpected launcher change')


def run_fifo(args, folder, label):
    """The earlier runner did not mount test fixtures. Include both pinned files."""
    name = 'fifo-' + uuid4().hex
    mounts = {
        ADAPTERS / 'inside.py': '/inside.py',
        folder / 'tests' / 'test.sh': '/tests/test.sh',
        folder / 'tests' / 'test_outputs.py': '/tests/test_outputs.py',
        folder / 'tests' / 'private_data': '/tests/private_data',
        args.overlay: '/overlay',
    }
    cmd = [
        'docker', 'run', '--rm', '--pull', 'never', '--name', name, '--network', 'none',
        '--cap-drop', 'ALL', '--pids-limit', '240', '--security-opt', 'no-new-privileges',
        '--memory', '2300m', '--cpus', '2', '--entrypoint', 'python',
    ]
    for src, dst in mounts.items():
        if not src.exists() or ':' in str(src.resolve()):
            raise ValueError('Invalid input')
        cmd.extend(['-v', f'{src.resolve()}:{dst}:ro'])
    cmd.extend([grade.IMAGE, '-I', '-u', '-c', PREBUILD, FIFO])
    log = args.out / (label + '.log')
    with log.open('wb') as stream:
        try:
            p = subprocess.run(cmd, timeout=args.timeout, stdout=stream, stderr=subprocess.STDOUT)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', name], capture_output=True)
            raise
    body, marker, result = log.read_text(errors='replace').rpartition('\nGRADE ')
    if p.returncode or not marker:
        raise RuntimeError(f'Check the private {label} container log')
    return grade.parse(body, json.loads(result))[0]


def prepare(row, path, overlay):
    if row['agent'] == 'jitto-build':
        recover_jitto.recover(path, overlay)
    elif row['agent'] == 'data-agent':
        # One FIFO attempt requested a nonexistent tool. There was no write.
        for op, params, result in data_agent.calls(path):
            if op == 'echo' and not (params['command'] == 'echo $DB_TYPE' and
                                    result.startswith('<tool_use_error>Error: No such tool available: echo')):
                raise ValueError('Unrecognized echo call')
        data_agent.save(overlay, data_agent.reconstruct(path)[0])
    else:
        raise ValueError('Unexpected agent')
    for p in [overlay, *overlay.rglob('*')]:
        if p.is_symlink():
            raise ValueError('Unexpected symlink')
        p.chmod(0o755 if p.is_dir() else 0o644)


def invoke(row, raw, base, dest):
    task, uid = row['task'], row['trial']
    archive = raw / (uid + '.tgz')
    if row['digest'] != PINS['tasks'][task]['digest'] or digest(archive) != PINS['trials'][uid]:
        raise ValueError(f'Unexpected input for {uid}')
    output = dest / uid
    output.mkdir(parents=True, exist_ok=False)
    overlay = output / 'overlay'
    prepare(row, archive, overlay)
    args = SimpleNamespace(task=base/'archive'/task,
                           patch=base/'upstream'/task/'tests/test_outputs.py',
                           overlay=overlay, out=output, timeout=540)
    summary = dict(trial=uid, task=task, archive_sha256=digest(archive),
                   overlay_sha256=grade.inventory(overlay), archived=grade.archived(archive)[0])
    for label, side in zip(('original','patched'), LAYERS):
        if task == FIFO:
            result = run_fifo(args, base/side/task, label)
        else:
            result = grade.run(args, label)[0]
        summary[label] = result
        print(uid, label, result['state'], result.get('reward'), flush=True)
    if grade.inventory(overlay) != summary['overlay_sha256']:
        raise ValueError('Overlay changed')
    (output/'summary.json').write_text(json.dumps(summary,indent=2))


def compact(info):
    return {k: info.get(k) for k in ('reward','state','collected','passed','failed','errors',
                                    'skipped','status_sha256','failed_ids','error_ids')}


def report(row, raw, dest):
    uid = row['trial']
    output = dest/uid
    detail = json.loads((output/'summary.json').read_text())
    archive = raw / (uid + '.tgz')
    if digest(archive) != detail['archive_sha256'] or detail['archive_sha256'] != PINS['trials'][uid]:
        raise ValueError('Unexpected summary input')
    if uid != detail['trial'] or detail['overlay_sha256'] != grade.inventory(output/'overlay'):
        raise ValueError('Inconsistent overlay summary')
    original, baseline, after = [compact(detail[k]) for k in ['archived','original','patched']]
    evidence = None
    if row['task'] == CART:
        with tarfile.open(archive,'r:gz') as tf:
            member = tf.getmember('verifier/test-stdout.txt')
            if not member.isfile() or member.size > 16 << 20:
                raise ValueError('Unexpected test log')
            recorded = tf.extractfile(member).read().decode(errors='replace')
        evidence = {
            'archive_final_score_name_error': ERROR in recorded,
            'baseline_final_score_name_error': ERROR in (output/'original.log').read_text(errors='replace'),
            'upstream_final_score_name_error': ERROR in (output/'patched.log').read_text(errors='replace')
        }
        if not evidence['archive_final_score_name_error'] or not evidence['baseline_final_score_name_error']:
            raise ValueError('Cart failures have a different origin')
    matched = (baseline['state'] == original['state'] == 'scored'
               and original['reward'] == baseline['reward'] == row['score']
               and baseline['status_sha256'] == original['status_sha256']
               and baseline['collected'] == original['collected'])
    paired = matched and after['state'] == 'scored'
    return dict(trial=uid, task=row['task'], archive_sha256=detail['archive_sha256'],
                overlay_sha256=detail['overlay_sha256'], archived=original, original=baseline,
                upstream=after, baseline_matches=matched, evidence=evidence,
                status='paired' if paired else 'baseline-mismatch' if not matched else 'replay-error',
                baseline=baseline['reward'], replay=after['reward'],
                delta=after['reward']-baseline['reward'] if paired else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('sources', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--workers',type=int,default=2,choices=[1,2,3])
    args = parser.parse_args()
    os.umask(0o077)
    validate_sources(args.sources)
    rows = [r for r in json.loads((HERE/'roster.json').read_text()) if r['trial'] in PINS['trials']]
    if len(rows) != len(PINS['trials']) or {r['trial'] for r in rows} != set(PINS['trials']):
        raise ValueError('Incomplete roster')
    data_agent.READERS.add('echo')
    args.output.mkdir(parents=True,exist_ok=False)
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(lambda r: invoke(r, args.raw, args.sources, args.output),rows))
    summaries = [report(r,args.raw,args.output) for r in rows]
    (args.output/'snow_results.json').write_text(json.dumps(summaries,indent=2)+'\n')


if __name__ == '__main__':
    main()
