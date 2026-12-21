"""Propose small source edits for position scorers that ignore extra words.

This deliberately narrow detector requires BOTH an observed full-credit extension
on the unpatched scorer and a matching enumerate + length guard + denominator.
Inspect generated changes before submitting them upstream.
"""

import argparse
import ast
import json
from pathlib import Path


def pairs(method):
    loops = [n for n in ast.walk(method) if isinstance(n, (ast.For, ast.comprehension))]
    for loop in loops:
        match loop:
            case ast.For(target=target, iter=it) | ast.comprehension(
                target=target, iter=it
            ):
                pass
        if not isinstance(target, ast.Tuple) or len(target.elts) != 2:
            continue
        if (
            not isinstance(it, ast.Call)
            or ast.unparse(it.func) != "enumerate"
            or len(it.args) != 1
        ):
            continue
        source = ast.unparse(it.args[0])
        index = ast.unparse(target.elts[0])
        for check in ast.walk(loop):
            match check:
                case ast.Compare(
                    left=ast.Name(id=i),
                    ops=[ast.Lt()],
                    comparators=[
                        ast.Call(func=ast.Name(id="len"), args=[ast.Name(id=other)])
                    ],
                ) if i == index and source != other:
                    yield source, other


def edits(method):
    for a, b in pairs(method):
        for op in ast.walk(method):
            if isinstance(op, ast.BinOp) and isinstance(op.op, ast.Div):
                denominator = op.right
            elif isinstance(op, ast.Assign) and isinstance(op.value, ast.Call):
                # Some scorers divide by a local that stores the total length.
                temp = ast.unparse(op.targets[0])
                if not any(
                    isinstance(n, ast.BinOp)
                    and isinstance(n.op, ast.Div)
                    and ast.unparse(n.right) == temp
                    for n in ast.walk(method)
                ):
                    continue
                denominator = op.value
            else:
                continue
            for expected, supplied in [(a, b), (b, a)]:
                if ast.unparse(denominator) == f"len({expected})":
                    yield denominator, f"max(len({expected}), len({supplied}))"


def propose(text, delimiter):
    tree = ast.parse(text)
    (klass,) = (
        c
        for c in tree.body
        if isinstance(c, ast.ClassDef)
        and any(
            isinstance(m, ast.FunctionDef) and m.name == "score_answer" for m in c.body
        )
    )
    candidates = [
        e
        for method in klass.body
        if isinstance(method, ast.FunctionDef)
        for e in edits(method)
    ]
    if len(candidates) != 1:
        return
    node, replacement = candidates[0]
    lines = text.splitlines(keepends=True)
    pos = node.lineno - 1
    assert node.end_lineno == node.lineno
    lines[pos] = (
        lines[pos][: node.col_offset] + replacement + lines[pos][node.end_col_offset :]
    )
    if "Each word in the expected answer" in lines[pos - 1]:
        lines[pos - 1] = (
            "        # Count both missing and extra words as unmatched positions.\n"
        )
    name = klass.name.removesuffix("Dataset")
    test = f"""

def test_extra_words_reduce_partial_credit():
    dataset = {name}Dataset({name}Config(seed=42, size=1))
    item = dataset[0]
    answer = item["answer"]
    words = answer.split("{delimiter}")
    n = len(words)

    assert dataset.score_answer(answer, item) == 1.0
    assert dataset.score_answer(answer + "{delimiter}" + words[-1], item) == pytest.approx(n / (n + 1))
    assert dataset.score_answer("{delimiter}".join(words[:-1]), item) == pytest.approx((n - 1) / n)
"""
    return "".join(lines), test


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout", type=Path)
    p.add_argument("results", type=Path)
    args = p.parse_args()
    sample = json.loads(Path(__file__).with_name("sample.json").read_text())
    for key, row in json.loads(args.results.read_text()).items():
        if row["scores"]["reference"] != 1:
            continue
        for evidence, delimiter in (("extra_csv", ", "), ("extra_word", " ")):
            if row["scores"].get(evidence) != 1:
                continue
            src = args.checkout / sample[key]["main"]["file"]
            tests = args.checkout / "tests" / f"test_{src.stem}.py"
            patch = propose(src.read_text(), delimiter)
            if patch:
                new_src, regression = patch
                assert (
                    "def test_extra_words_reduce_partial_credit"
                    not in tests.read_text()
                )
                ast.parse(new_src)
                ast.parse(regression)
                src.write_text(new_src)
                tests.write_text(tests.read_text().rstrip() + "\n" + regression)
                print(src.name, evidence)
                break


if __name__ == "__main__":
    main()
