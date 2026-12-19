"""Repeat the public Terminal-Bench 4.1 graded-artifact checks in Docker."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
REV = "4070d6cef56a7d20cb5dc98d5e10ada88a6b9440"
TAG = "v4.1.0"
URL = "https://github.com/harbor-framework/terminal-bench.git"
TASKS = (ROOT/"tasks.txt").read_text().split()
assert len(TASKS) == len(set(TASKS)) == 10

def git(source, *args):
    return subprocess.check_output(["git","-C",str(source),*args], text=True).strip()

def collect(source, name):
    path = "tasks/" + name
    if not (source/path/"instruction.md").is_file():
        raise RuntimeError(f"Missing {path} in working tree")
    if git(source, "status", "--porcelain", "--ignored", "--", path):
        raise RuntimeError(f"Modified input tree for {name}")
    command = ["sh", str(ROOT/"one.sh"), name, str(source), str(ROOT/"probes")]
    data = subprocess.check_output(command, text=True)
    result = json.loads(data)
    print(f"Completed {name}", file=sys.stderr, flush=True)
    return name, result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*", help="Use exact names from tasks.txt. Defaults to all ten.")
    parser.add_argument("--source", type=Path, help="Already checked out clean v4.1.0 tree")
    parser.add_argument("--no-build", action="store_true", help="Use existing reward-order:tb41-py12 and py13 images")
    parser.add_argument("--out", type=Path, help="Optional local JSON output")
    parser.add_argument("-j", type=int, default=1, choices=[1,2,3])
    args = parser.parse_args()
    selected = args.tasks or TASKS
    if not set(selected).issubset(TASKS) or len(set(selected)) != len(selected):
        parser.error("Unknown task name or duplicate selection")
    with TemporaryDirectory() as temp:
        src = args.source or Path(temp)/"upstream"
        if args.source is None:
            subprocess.run(["git","clone","--quiet","--depth","1","--filter=blob:none",
                            "--sparse","--branch",TAG,URL,str(src)],check=True)
            git(src, "sparse-checkout", "set", *["tasks/"+n for n in selected])
        if git(src, "rev-parse", "HEAD") != REV:
            raise RuntimeError("Wrong upstream checkout")
        if not args.no_build:
            for ver in ("12","13"):
                subprocess.run(["sh",str(ROOT/"images/build.sh"),ver],check=True,stdout=sys.stderr)
        with ThreadPoolExecutor(args.j) as pool:
            raw = dict(pool.map(lambda name: collect(src,name), selected))
    payload = json.dumps(raw, indent=2, sort_keys=True, allow_nan=False)+"\n"
    if args.out:
        args.out.write_text(payload)
    else:
        print(payload,end="")
    published = json.loads((ROOT/"results.json").read_text())["tasks"]
    changed = [n for n in selected if raw[n] != published[n]["observed"]]
    print(f"{len(selected)} compared, {len(changed)} differ from release. {changed}",file=sys.stderr)
    return int(bool(changed))

if __name__ == "__main__":
    raise SystemExit(main())
