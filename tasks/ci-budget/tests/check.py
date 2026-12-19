import json
from pathlib import Path
from grade import score

def read_plan(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 100_000:
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (ValueError, RecursionError):
        return None

data = json.loads(Path('/app/release.json').read_text())
result = score(read_plan(Path('/app/output/report.json')), data)
if not 0 <= result <= 1:
    raise RuntimeError('unbounded reward, review the optimum')
Path('/logs/verifier/reward.txt').write_text(str(result) + '\n')
print('reward', result)
