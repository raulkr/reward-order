"""Check meaning, including every event, independently of the producing program."""
import json
from pathlib import Path
import sys

def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError('duplicate key')
    return data

def fail(message):
    print("FAIL", message)
    sys.exit(42)

gold = json.loads(Path(__file__).with_name('expected.json').read_text())
path = Path('/app/output/report.json')
try:
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 1_000_000:
        fail('missing or invalid report')
    data = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)
except (OSError, ValueError, RecursionError) as error:
    fail(type(error).__name__)
if not isinstance(data, dict) or data.keys() != gold.keys():
    fail('affected ID set differs')
for key, labels in gold.items():
    items = data[key]
    if (not isinstance(items, list) or not all(isinstance(e, str) for e in items)
            or len(items) != len(labels) or set(items) != set(labels)):
        fail('event mismatch for ' + key)
print('PASS', len(gold), 'affected IDs and all their events')
