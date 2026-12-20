"""Check whether the previously populated axes actually have no data after editing."""

import json
import sys
from pathlib import Path

from run import invoke


def main():
    taskroot, prior, out = map(Path, sys.argv[1:])
    out.mkdir(exist_ok=True, parents=True)
    for f in sorted(prior.glob("*.json")):
        d = json.loads(f.read_text()).get("erase_plot", {})
        if d.get("reward") == 1 and d.get("events"):
            (task,) = taskroot.glob("*/" + f.stem)
            if not invoke((task.resolve(), out / f.name, ["confirm_empty"])):
                raise SystemExit(1)


if __name__ == "__main__":
    main()
