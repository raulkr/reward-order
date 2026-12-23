"""Read-only identity, reward and overlap checks for the new 1,000 trials.

Supply the private cache of <Hub trial UUID>.tgz files. No code or files from
the archives are installed, extracted to disk or executed. The optional previous
cache checks exact trajectory reuse against the preceding 1,000 attempts.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import tarfile
from uuid import UUID

HERE = Path(__file__).resolve().parent
BLOCK = 1 << 20
MAX_RAW = 1 << 30
MAX_EXPANDED = 3 << 30
TRAJECTORY = 'agent/trajectory.json'
WANTED = {'result.json', 'lock.json', 'verifier/reward.txt', 'verifier/reward.json',
          'verifier/judge_result.json', TRAJECTORY}


def require(test, message):
    if not test:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_bytes())


def fingerprint(handle):
    digest = sha256()
    for part in iter(lambda: handle.read(BLOCK), b''):
        digest.update(part)
    return digest.hexdigest()


class Limited:
    """Bound the total inflated stream, including skipped tar members."""
    def __init__(self, handle):
        self.handle = handle
        self.remaining = MAX_EXPANDED

    def read(self, n):
        require(0 <= n <= BLOCK, 'Unexpected stream request')
        blob = self.handle.read(n)
        self.remaining -= len(blob)
        require(self.remaining >= 0, 'Expanded archive too large')
        return blob


def fields(path, wanted=WANTED):
    require(path.is_file() and not path.is_symlink(), 'Missing archive or symbolic link')
    require(0 < path.stat().st_size <= MAX_RAW, 'Archive size outside bounds')
    found = {}
    with path.open('rb') as raw:
        archive_hash = fingerprint(raw)
        raw.seek(0)
        with gzip.GzipFile(fileobj=raw) as stream, tarfile.open(
                fileobj=Limited(stream), mode='r|', bufsize=128 << 10) as archive:
            for i, member in enumerate(archive):
                require(i < 100_000 and 0 <= member.size <= MAX_EXPANDED, 'Unexpected tar layout')
                if member.name not in wanted:
                    continue
                require(member.name not in found and member.isfile(), 'Repeated or non-file member')
                with archive.extractfile(member) as handle:
                    if member.name == TRAJECTORY:
                        require(member.size > 0, 'Empty trajectory')
                        found[member.name] = fingerprint(handle)
                    else:
                        require(member.size <= 16 * BLOCK, 'Metadata too large')
                        found[member.name] = handle.read()
            while stream.read(BLOCK):
                require(stream.tell() <= MAX_EXPANDED, 'Excessive trailing data')
    return archive_hash, found


def inspect(folder, row):
    uid = str(UUID(row['trial']))
    archive_hash, parts = fields(folder / (uid + '.tgz'))
    result = json.loads(parts['result.json'])
    lock = json.loads(parts['lock.json'])['task']
    require(lock['digest'] == row['digest'], 'Task digest mismatch')
    require(result['task_name'].split('/')[-1] == row['task'], 'Task name mismatch')
    same_id = result['id'] == uid
    if not same_id:
        start = datetime.fromisoformat(row['start'].replace('Z', '+00:00'))
        actual = datetime.fromisoformat(result['started_at'].replace('Z', '+00:00'))
        require(result['trial_name'] == row['name'] and
                abs((actual - start).total_seconds()) < .001, 'Trial name or timestamp mismatch')
    require(TRAJECTORY in parts, 'Missing trajectory')
    scores = {}
    if 'verifier/reward.txt' in parts:
        scores['txt'] = float(parts['verifier/reward.txt'])
    if 'verifier/reward.json' in parts:
        scores['json'] = json.loads(parts['verifier/reward.json'])['reward']
    require(scores, 'Missing reward files')
    if 'verifier/judge_result.json' in parts:
        scores['judge'] = json.loads(parts['verifier/judge_result.json'])['score']
    recorded = result['verifier_result']['rewards']['reward']
    require(recorded == row['score'] and recorded in (0, 1)
            and all(value == recorded for value in scores.values()), 'Reward mismatch')
    return {'trial': uid, 'archive_sha256': archive_hash, 'trajectory_sha256': parts[TRAJECTORY],
            'identity': 'uuid' if same_id else 'name+time', 'digest_match': True,
            'reward_files': '+'.join(scores), 'score': row['score']}


def status(folder, row):
    try:
        return inspect(folder, row)
    except (ValueError, KeyError, OSError, tarfile.TarError, EOFError, TypeError) as error:
        # Keep errors free of agent data, even if the original error quotes a payload.
        if type(error) is ValueError and str(error) in {
                'Missing archive or symbolic link', 'Archive size outside bounds',
                'Task digest mismatch', 'Task name mismatch', 'Trial name or timestamp mismatch',
                'Missing trajectory', 'Missing reward files', 'Reward mismatch'}:
            reason = str(error)
        else:
            reason = type(error).__name__
        return {'trial': row['trial'], 'error': reason}


def prior(folder, row):
    path = folder / (str(UUID(row['trial'])) + '.tgz')
    archive_hash, parts = fields(path, {TRAJECTORY})
    require(archive_hash == row['archive_sha256'], 'Prior archive pin mismatch')
    return parts[TRAJECTORY]


def check(rows, previous=None, workers=3):
    roster = read_json(HERE/'roster.json')
    require([r['trial'] for r in rows] == [r['trial'] for r in roster], 'Trial order changed')
    identifiers = {(r['name'], r['start']) for r in roster}
    previous_names = read_json(HERE.parent/'attempts-1000'/'hub.json')
    require(len(identifiers) == len(roster), 'Repeated trial name and timestamp')
    require(identifiers.isdisjoint(map(tuple, previous_names.values())),
            'Previously observed trial name and timestamp')
    older = read_json(HERE.parent/'replay-84'/'archives.json')
    last = read_json(HERE.parent/'attempts-1000'/'screen.json')
    require(len(rows) == 1000 and len(older) == 84 and len(last) == 1000, 'Wrong sample size')
    for key in ('trial', 'archive_sha256', 'trajectory_sha256'):
        hashes = [r[key] for r in rows if key in r]
        previous_hashes = {r[key] for r in older + last if key in r}
        if key == 'trajectory_sha256' and previous is not None:
            with ThreadPoolExecutor(workers) as pool:
                previous_hashes.update(pool.map(lambda row: prior(previous, row), last))
        print(key, 'distinct', len(set(hashes)), 'compared with', len(previous_hashes),
              'earlier values, overlap', len(set(hashes) & previous_hashes), flush=True)
        require(len(hashes) == len(set(hashes)), 'Duplicate ' + key)
        require(set(hashes).isdisjoint(previous_hashes), 'Previously included ' + key)
    for key in ('identity', 'reward_files', 'score', 'error'):
        print(key, dict(Counter(r[key] for r in rows if key in r)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('--previous', type=Path, help='previous 1,000-trial cache for extra trajectory checks')
    parser.add_argument('--write', action='store_true', help='write the initial archive index')
    parser.add_argument('--workers', type=int, default=3, choices=range(1, 9))
    args = parser.parse_args()
    roster = read_json(HERE/'roster.json')
    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(lambda r: status(args.raw, r), roster))
    check(rows, args.previous, args.workers)
    dest = HERE/'archives.json'
    if args.write:
        require(all('error' not in r for r in rows), 'Could not verify all archives')
        dest.write_text(json.dumps(rows, indent=2) + '\n')
    require(rows == read_json(dest), 'Disagreement with published archive index')


if __name__ == '__main__':
    main()
