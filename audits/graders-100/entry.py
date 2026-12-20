"""Coverage check for graders without observed return events."""

import json
import sys
from pathlib import Path

from run import invoke


def main():
    root, first, out = map(Path, sys.argv[1:])
    out.mkdir(exist_ok=True, parents=True)
    for f in sorted(first.glob("*.json")):
        results = json.loads(f.read_text())
        if not any(v.get("events") for v in results.values()):
            (d,) = root.glob("*/" + f.stem)
            if not invoke((d.resolve(), out / f.name, ["entry_check"])):
                raise SystemExit(1)


if __name__ == "__main__":
    main()
