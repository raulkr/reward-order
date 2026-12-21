"""Run the unmodified Harbor Python verifier on candidate answer files inside Docker.

The scorer is selected by the existing test_output.py using dataset_name.txt.
No task-specific mutation, oracle code, replacement verifier, or reward stub.
"""

import ast
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
from decimal import Decimal
import hashlib
import inspect
import io
import json
import math
from pathlib import Path
import re
import runpy
import sys
import textwrap

import reasoning_gym

HERE = Path(__file__).resolve().parent
REWARD = Path("/logs/verifier/reward.txt")
ANSWER = Path("/workspace/answer.txt")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(task):
    tests = task / "tests"
    name = (tests / "dataset_name.txt").read_text().strip()
    params = json.loads((tests / "dataset_params.json").read_text())
    method = reasoning_gym.create_dataset(name, **params).score_answer
    body = ast.parse(textwrap.dedent(inspect.getsource(method))).body[0]
    if ast.get_docstring(body) is not None:
        body.body = body.body[1:]
    tree = ast.dump(
        ast.Module(body=body.body, type_ignores=[]),
        include_attributes=False,
        show_empty=True,
    )
    return digest(tree.encode())


def variants(answer, metadata):
    """Use syntax or a declared time format. Every flag needs review."""
    yield "reference", answer
    yield "padding", " \n" + answer + "\n "
    yield "empty", ""
    yield "placeholder", "unknown"
    yield "shorten", answer[:-1]
    yield "extend", answer + "x"
    yield "reverse", answer[::-1]
    yield "repeat", answer + "\n" + answer
    if re.fullmatch(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", answer):
        n = Decimal(answer)
        if n:
            yield "negate", str(-n)
        yield "add_one", str(n + 1)
        yield "nonfinite", "NaN"
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:/\d+)?", answer):
        yield "suffix_number", answer + " 99"
    if re.search(r"\d", answer) and not answer.startswith("["):
        yield "plus_term", answer + " + 1"
    if answer.lower() in {"true", "false"}:
        yield "opposite", str(answer.lower() == "false")
    if ":" in answer:
        yield "extra_field", answer + ":19"
    if metadata.get("expected_format") == "HH:MM:SS.mmm":
        elapsed = datetime.fromisoformat(metadata["end_time"]) - datetime.fromisoformat(
            metadata["start_time"]
        )
        hours, remainder = divmod(elapsed.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        ms = elapsed.microseconds // 1000
        yield "recompute_ms", f"{elapsed.days * 24 + hours:02d}:{minutes:02d}:{seconds:02d}.{ms:03d}"
    if "," in answer and not answer.startswith(("[", "{")):
        words = [w.strip() for w in answer.split(",")]
        yield "drop_csv", ", ".join(words[:-1])
        yield "extra_csv", answer + ", extra"
        yield "duplicate_csv", answer + ", " + words[-1]
        yield "reverse_csv", ", ".join(reversed(words))
    if len(answer.split()) > 1:
        words = answer.split()
        yield "drop_word", " ".join(words[:-1])
        yield "extra_word", answer + " extra"
        yield "duplicate_word", answer + " " + words[-1]
        yield "reverse_words", " ".join(reversed(words))
    if answer.startswith("["):
        seq = json.loads(answer)
        if isinstance(seq, list) and seq:
            yield "drop_item", json.dumps(seq[:-1])
            yield "append_item", json.dumps(seq + ["extra"])
            yield "duplicate_item", json.dumps(seq + [seq[-1]])
            yield "reverse_items", json.dumps(seq[::-1])
            yield "object", "{}"
            if isinstance(seq[0], list) and seq[0]:
                if type(seq[0][0]) == int and seq[0][0] in (0, 1):
                    yield "flip_cell", json.dumps(
                        [[1 - seq[0][0], *seq[0][1:]], *seq[1:]]
                    )
                yield "extra_cell", json.dumps([seq[0] + [seq[0][-1]], *seq[1:]])
                yield "drop_cell", json.dumps([seq[0][:-1], *seq[1:]])


def score(task, answer):
    REWARD.unlink(missing_ok=True)
    ANSWER.write_text(answer)
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        try:
            runpy.run_path(str(task / "tests/test_output.py"), run_name="__main__")
        except SystemExit as result:
            assert result.code in (0, 1)
    if not REWARD.is_file():
        print(task.name, output.getvalue().splitlines()[-1][:100], file=sys.stderr)
        return None
    score = float(REWARD.read_text())
    if not math.isfinite(score):
        raise ValueError("Non-finite reward")
    return score


def main():
    kind = sys.argv[1]
    sample = json.loads((HERE / "sample.json").read_text())
    output = {}
    for key, row in sample.items():
        task = Path("/tasks") / key
        for path, checksum in row["files"].items():
            assert digest((task / path).read_bytes()) == checksum, (key, path)
        shape = fingerprint(task)
        if kind in {"release", "main"}:
            assert shape == row[kind]["body"], (key, shape)
        answer = (task / "solution/answer.txt").read_text().strip()
        assert (
            answer
            and answer
            == str(
                json.loads((task / "tests/entry_data.json").read_text())["answer"]
            ).strip()
        )
        scores = {}
        seen = set()
        metadata = json.loads((task / "tests/entry_data.json").read_text())["metadata"]
        for op, text in variants(answer, metadata):
            if text in seen:
                continue
            seen.add(text)
            scores[op] = score(task, text)
        valid = {"reference", "padding", "recompute_ms"}
        flags = [
            op
            for op, value in scores.items()
            if value is None or value < 0 or value > 1 or (value == 1) != (op in valid)
        ]
        print(row["name"], scores["reference"], flags, file=sys.stderr, flush=True)
        output[key] = dict(name=row["name"], shape=shape, scores=scores, flags=flags)
    assert len({row["shape"] for row in output.values()}) == len(sample)
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
