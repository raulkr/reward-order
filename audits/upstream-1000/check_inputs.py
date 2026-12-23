"""Verify archived inputs against Terminal-Bench replay summaries without running graders."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path

from tb_replay import INPUTS, payload

HERE = Path(__file__).resolve().parent
KEYS = ('task', 'recorded', 'artifact_count', 'input_sha256')


def read(path):
    return json.loads(path.read_text())


def inspect(raw, row, pins):
    uid = row['trial']
    path = raw / (uid + '.tgz')
    assert path.is_file() and not path.is_symlink() and path.stat().st_size <= 600 << 20, uid
    with path.open('rb') as archive:
        assert file_digest(archive, 'sha256').hexdigest() == pins[uid], uid
    saved = payload(raw, row)['inputs']
    assert not saved or set(saved) == set(INPUTS[row['task']].split()), uid
    return dict(trial=uid, task=row['task'], recorded=row['score'], artifact_count=len(saved),
                input_sha256=sha256(json.dumps(saved, sort_keys=True).encode()).hexdigest())


def verify(records, results, local=None):
    hosted = {r['trial']: r for r in results}
    assert len(records) == len(hosted) == len(results) == 620
    assert {r['trial'] for r in records} == hosted.keys()
    for r in records:
        uid = r['trial']
        assert all(r[k] == hosted[uid][k] for k in KEYS), uid
    print(len(records), 'hosted input hashes and artifact counts matched')
    if local:
        checks = [read(p) for p in sorted(local.glob('*.json'))]
        assert len(checks) == len({r['trial'] for r in checks}) == 40
        assert sorted(Counter(r['task'] for r in checks).values()) == [5] * 8
        for r in checks:
            uid = r['trial']
            other = hosted[uid]
            assert all(r[k] == other[k] for k in KEYS), uid
            assert all(r[side]['score'] in (0, 1) and r[side]['score'] == other[side]['score']
                       for side in ('base', 'head')), uid
        print(len(checks), 'local spot checks matched both hosted scores and inputs')


def main():
    if not __debug__:
        raise SystemExit('Run with assertions enabled')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw', type=Path, help='Directory of archived trial .tgz files')
    p.add_argument('--results', type=Path, default=HERE/'tb_results.json')
    p.add_argument('--local', type=Path, help='Optional directory of 40 private local replay summaries')
    p.add_argument('--index-only', type=Path, help='Save only an input inventory before results arrive')
    args = p.parse_args()
    os.umask(0o077)
    rows = [r for r in read(HERE/'roster.json') if r['benchmark'] == 'terminal-bench-4.0']
    pins = {r['trial']: r['archive_sha256'] for r in read(HERE/'archives.json')}
    assert len(rows) == len({r['trial'] for r in rows}) == 620
    with ThreadPoolExecutor(3) as pool:
        records = list(pool.map(lambda row: inspect(args.raw, row, pins), rows))
    print(len(records), 'archives verified,', sum(not r['artifact_count'] for r in records), 'empty inputs')
    if args.index_only:
        with args.index_only.open('x') as out:
            json.dump(records, out, indent=2)
            out.write('\n')
    else:
        verify(records, read(args.results), args.local)


if __name__ == '__main__':
    main()
