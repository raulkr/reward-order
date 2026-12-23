"""Reconstruct the six pinned attempts, correct the expected rows, and grade both ways.

Place beside attempts-1000/roster.json and run with private raw, task and output dirs.
Only offline, disposable, restricted containers run the recovered dbt projects.
"""
import argparse
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

TASK = 'dbt-monthly-channel-revenue'
DIGEST = 'sha256:b330764a838a6ccc251de5811ba522e7a0e9033d1177cdeca55548246ba05f51'
TASK_HASHES = {
    'instruction.md': 'bb83be9e12a221f29a80eb91e17e773254aac2ec15c5ccd75b332488b93382cb',
    'tests/test.sh': 'e204c50c64e462ccb35ae98fd6fc3067fa1f8e48dd33f39fa3314225b3f9508f',
    'tests/test_outputs.py': 'b7133d415cffe777928192a0778f7b2b5d2fa738d6c15a6750d439b071d7c6ac',
}
RAW_HASHES = [
    '824df4a07d8f59749bc69e5d72892fb757653c208f988c2ed3f3f1d96b3cbab8',
    '01be88141dbe77b98307a7efda36bee4685d0b8a5dbc6ef6abc17d02a70be7da',
    '875d0323e30550793c161da91c4adf3f2e16ef8987391bd81d6082835bd02a3d',
    'c8b4967dff836efd059d99025981592b1078b8d3be24d1bdd318fe44d752699b',
    'c6da2f7912291821536a84bf539ad39a7be1eaf0fd2118f78fc3123ec5b6f0ee',
    '7e3a0c7cf917c378f95420caee71a1380cf0e1b5ec237e47db108d609fc3ebd7'
]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def recommend(tier, momentum, efficiency, streak, share):
    if momentum >= 80 and efficiency >= 70 and streak >= 3:
        return 'Invest Heavily'
    if tier == 'Market Leader' or (momentum >= 70 and share >= 20):
        return 'Scale Up'
    if tier in ('Strong Performer', 'Stable Core') and momentum >= 50 and efficiency >= 50:
        return 'Optimize'
    if tier == 'Growth Potential' or (tier == 'Emerging' and momentum >= 40):
        return 'Experiment'
    if tier in ('Stable Core', 'Niche') and streak >= 1:
        return 'Maintain'
    if tier == 'At Risk' and streak == 0 and momentum < 20 and efficiency < 30:
        return 'Divest'
    if tier == 'At Risk' or momentum < 30:
        return 'Review'
    return 'Monitor'


def correct(source):
    """Change exactly 29 scalar literals. Do not import the verifier."""
    tree = ast.parse(source)
    node, = (s.value for s in tree.body if isinstance(s, ast.Assign)
             and getattr(s.targets[0], 'id', None) == 'ALL_ROWS_GROUND_TRUTH')
    rows = ast.literal_eval(node)
    assert len(rows) == 51
    streaks, changes = Counter(), Counter()
    lines = source.splitlines(keepends=True)
    for values, row in zip(rows, node.elts):
        date, channel, _, _, share, growth, _, stored, mom, eff, rec, tier = values
        streak = streaks[channel] + 1 if growth is not None and growth > 0 else 0
        streaks[channel] = streak
        corrected = recommend(tier, mom, eff, streak, share)
        for k, new in ((10, corrected), (7, streak)):
            if values[k] == new:
                continue
            changes[k] += 1
            cell = row.elts[k]
            idx = cell.lineno - 1
            line = lines[idx]
            assert line.isascii() and cell.lineno == cell.end_lineno
            assert ast.literal_eval(line[cell.col_offset:cell.end_col_offset]) == values[k]
            lines[idx] = line[:cell.col_offset] + repr(new) + line[cell.end_col_offset:]
    assert changes == {7: 28, 10: 1}
    return ''.join(lines)


def jitto_files(jitto, archive):
    plan = jitto.plan(archive)
    edits = plan.pop() if plan[-1][0] == 'python' else None
    files = jitto.direct(plan)
    if edits:
        # One trace records replacement of SQL named window clauses. Read only
        # the literal string pairs from those three calls, never run the script.
        path = '/app/dbt_models_duckdb/models/marts/channel/monthly_channel_performance.sql'
        calls = [s.value for s in ast.parse(edits[-1]).body if isinstance(s, ast.Assign)
                 and isinstance(s.value, ast.Call) and isinstance(s.value.func, ast.Attribute)
                 and s.value.func.attr == 'replace']
        assert len(calls) == 3
        for c in calls:
            before, after = map(ast.literal_eval, c.args)
            assert before in files[path]
            files[path] = files[path].replace(before, after)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('task', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--audit', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--workers', type=int, choices=[1, 2], default=2)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError('Checks require Python assertions')
    os.umask(0o077)
    adapters = args.audit.parent / 'replay-84'
    sys.path.insert(0, str(adapters.resolve()))
    import jitto, data_agent, grade
    assert args.task.name == TASK
    for name, expected in TASK_HASHES.items():
        assert sha(args.task/name) == expected
    rows = [r for r in json.loads((args.audit/'roster.json').read_text()) if r['task'] == TASK]
    assert len(rows) == 6 and {r['digest'] for r in rows} == {DIGEST}
    args.out.mkdir(parents=True, exist_ok=False)
    patch = args.out/'corrected.py'
    patch.write_text(correct((args.task/'tests/test_outputs.py').read_text()))
    patch.chmod(0o644)
    for r, expected in zip(rows, RAW_HASHES):
        uid = r['trial']
        archive = args.raw / (uid+'.tgz')
        assert sha(archive) == expected
        overlay = args.out / 'overlays' / uid
        if r['agent'] == 'jitto-build':
            jitto.dump(jitto_files(jitto, archive), overlay)
        else:
            assert r['agent'] == 'data-agent'
            data_agent.save(overlay, data_agent.reconstruct(archive)[0])
        for p in [overlay, *overlay.rglob('*')]:
            assert not p.is_symlink()
            p.chmod(0o755 if p.is_dir() else 0o644)
        print(uid, grade.inventory(overlay), flush=True)
    if args.prepare_only:
        return

    def run(r):
        uid = r['trial']
        dest = args.out/'runs'/uid
        subprocess.run([sys.executable, str(adapters/'grade.py'), str(args.task), str(patch),
                        str(args.out/'overlays'/uid), str(dest), '--archive',
                        str(args.raw/(uid+'.tgz'))], check=True, stdout=subprocess.DEVNULL)
        summary = json.loads((dest/'summary.json').read_text())
        print(uid, summary['matches_archived_tests'], summary['original']['state'],
              summary['patched']['state'], summary['patched']['reward'], flush=True)
        assert summary['matches_archived_tests'] and summary['added_tests'] == summary['removed_tests'] == 0
        result = {'trial': uid, 'overlay_sha256': summary['overlay_sha256']}
        for k in ['archived', 'original', 'patched']:
            trial = summary[k]
            assert trial['state'] == 'scored' and trial['collected'] == 95
            result[k] = {key: trial[key] for key in
                         ['reward', 'passed', 'failed', 'failed_ids', 'status_sha256']}
        assert result['archived'] == result['original']
        return result

    with ThreadPoolExecutor(args.workers) as pool:
        result = list(pool.map(run, rows))
    evidence = {'task': TASK, 'image': grade.IMAGE, 'task_digest': DIGEST,
                'files': TASK_HASHES, 'corrected_sha256': sha(patch), 'attempts': result}
    (args.out/'monthly.json').write_text(json.dumps(evidence, indent=2)+'\n')


if __name__ == '__main__':
    main()
