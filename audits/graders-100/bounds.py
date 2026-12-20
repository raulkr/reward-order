"""For a surviving numeric shift, shift numeric tables and arrays by 100."""

import json
import sys
from pathlib import Path

from run import invoke


def main():
    taskroot, prior, out = map(Path, sys.argv[1:])
    out.mkdir(exist_ok=True, parents=True)
    for f in sorted(prior.glob("*.json")):
        d = json.loads(f.read_text()).get("offset", {})
        if d.get("reward") == 1 and set(d.get("events", {})) & {"table_values", "array_values"}:
            (task,) = taskroot.glob("*/" + f.stem)
            if not invoke((task.resolve(), out / f.name, ["large_offset"])):
                raise SystemExit(1)


if __name__ == "__main__":
    main()
