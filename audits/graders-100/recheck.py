"""Run a second pass only where a real change survived, or controls were surprising."""

import argparse
import concurrent.futures as cf
import json
from pathlib import Path

from choose import BASE
from run import invoke


def select(results):
    return [k for k, v in results.items() if v.get("events") and v["reward"] == 1]


def todo(results):
    flags = select(results)
    if not flags and all(results[k]["reward"] == 1 for k in ("reference", "roundtrip")):
        return []
    return ["reference", "roundtrip", *flags] + (["omit_plot"] if "erase_plot" in flags else [])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("first", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("-j", type=int, default=3)
    args = p.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    queue = []
    for key in json.loads((BASE / "sample.json").read_text()):
        d = (args.directory / key).resolve()
        name = d.name + ".json"
        modes = todo(json.loads((args.first / name).read_text()))
        if modes:
            queue.append((d, args.output / name, modes))
    with cf.ThreadPoolExecutor(args.j) as pool:
        if not all(pool.map(invoke, queue)):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
