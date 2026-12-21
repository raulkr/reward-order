"""Propose a uniqueness check for a confirmed violation of an explicit dbt grain.

This only proposes patches. Check the prompt, the original solution, and a
duplicate-key counterexample before submitting any edit. When there is no
matching declaration or supported query shape the generator fails closed.
"""

import argparse
import ast
from dataclasses import dataclass
import difflib
import json
from pathlib import Path
import re
import textwrap


@dataclass(frozen=True)
class Grain:
    model: str
    keys: tuple[str, ...]
    line: int


def declarations(task):
    """Match single-model declarations and adjacent named model headings."""
    spec = (task / "instruction.md").read_text().lower()
    tests = (task / "tests/test_outputs.py").read_text().lower()
    sql = (task / "solution/solve.sh").read_text().lower()
    names = {
        n
        for n in re.findall(r"^\s*cat [^\n]*?/([a-z_][a-z_0-9]*)\.sql", sql, re.M)
        if n in tests and n in spec and not n.startswith("generate_")
    }
    current, heading = None, -100
    matches = {}
    lines = spec.splitlines()
    for num, line in enumerate(lines, 1):
        prefix, found, phrase = (
            line.replace("`", "").replace("*", "").partition("one row per ")
        )
        mentions = names.intersection(re.findall(r"\w+", prefix))
        if mentions:
            current = next(iter(mentions)) if len(mentions) == 1 else None
            heading = num
        if not current or (len(names) != 1 and num - heading > 36):
            continue
        bare = line.replace("`", "").replace("*", "")
        once = re.search(r"each (\w+) (?:should appear|appears) exactly once", bare)
        identity = re.match(
            r"\s*[-|]\s*(\w+_id)\s*(?:- |\| [^|]+\| )unique (?:\w+ )?identifier", bare
        )
        group = re.search(r"aggregation grain \(([^)]+)\)", bare)
        paired = re.match(r"(\w+) \+ (\w+)\b", phrase)
        if (
            once
            and once[1] == "combination"
            and num > 1
            and "group by:" in lines[num - 2]
        ):
            raw = lines[num - 2].split("group by:")[-1].replace("`", "")
            keys = tuple(x.strip() for x in raw.split(","))
        elif once and once[1] != "combination":
            noun = once[1]
            keys = (noun if "_" in noun else noun + "_id",)
            if noun == "state" and "groups by state_province" in spec:
                keys = ("state_province",)
        elif identity and num - heading <= 6:
            keys = (identity[1],)
        elif paired:
            keys = paired.groups()
        elif group or phrase.startswith("("):
            raw = group[1] if group else phrase[1:].partition(")")[0]
            keys = tuple(x.strip() for x in raw.split(","))
            if num < len(lines) and "required columns:" in lines[num]:
                # A row number can be distinct even when the named dimensions
                # collide. Prefer the name when the SQL synthesizes an ID this way.
                columns = re.findall(r"`(\w+)`", lines[num])
                observed = []
                for key in keys:
                    direct = [k for k in columns if k == key]
                    related = [
                        k
                        for k in columns
                        if k in (key + "_id", key + "_name") or k.endswith("_" + key)
                    ]
                    if key + "_id" in related and key + "_name" in related:
                        synthetic = re.search(
                            rf"row_number\(\)\s+over\s*\([^)]*\)\s+as\s+{key}_id\b", sql
                        )
                        related = [key + ("_name" if synthetic else "_id")]
                    observed.extend(direct or related or [key])
                keys = tuple(observed)
        elif metrics := re.search(r"\bmetrics \(per (\w+),\s*(\w+)\)", bare):
            keys = metrics.groups()
            if len(names) != 1 or (
                "for each (" + ", ".join(keys) + ")"
            ) not in spec.replace("`", ""):
                continue
        elif per := re.search(r"metrics to calculate \(per (\w+)\)", bare):
            entity = per[1]
            if len(names) != 1 or not re.search(
                rf"must contain every {entity}\b[^.\n]*non-null `?{entity}_id\b", spec
            ):
                continue
            keys = (entity + "_id",)
        elif not found:
            continue
        elif phrase.startswith("customer per month"):
            keys = ("customer_id", "order_month")
        else:
            # Only use explicit column names and unambiguous entity names.
            m = re.match(r"([a-z][a-z_0-9]*)(?=$|[. (])", phrase.strip())
            token = m[1] if m else ""
            if re.match(r"^[a-z_0-9]+ (?:per |and |\+)", phrase):
                continue
            if token.endswith("_id") or token == "month":
                keys = (token,)
            elif phrase.startswith("acquisition channel"):
                keys = ("acquisition_channel",)
            elif phrase.startswith("basket size category"):
                keys = ("basket_size_category",)
            elif phrase.startswith("product variant"):
                keys = ("variant_id",)
            elif token in {"customer", "channel", "product", "order", "warehouse"}:
                if re.search(r"\bper\b|\+|\bbefore\b", phrase):
                    continue
                keys = (token + "_id",)
            else:
                continue
        if not all(
            re.fullmatch(r"[a-z][a-z_0-9]*", k)
            and all(re.search(rf"\b{k}\b", src) for src in (sql, spec))
            for k in keys
        ):
            continue
        matches.setdefault(current, {}).setdefault(keys, num)
    for model, keysets in matches.items():
        if len(keysets) == 1:
            keys, line = next(iter(keysets.items()))
            yield Grain(model, keys, line)


def insert_after(src, node, code):
    lines = src.splitlines(keepends=True)
    pad = " " * node.col_offset
    end = node.end_lineno
    while end < len(lines) and lines[end].startswith(pad + "    #"):
        end += 1
    extra = "\n\n" if not pad and lines[end : end + 2] == ["\n", "\n"] else "\n"
    lines.insert(end, extra + textwrap.indent(code.strip(), pad) + "\n")
    return "".join(lines)


def row_patch(src, funcs, methods, grain):
    """Resolve *_rows -> query helper -> plain SELECT projection."""
    for fn in funcs.values():
        if not fn.name.endswith("_rows") or not fn.decorator_list:
            continue
        body = fn.body[-1]
        if not isinstance(body, ast.Return) or not isinstance(body.value, ast.Call):
            continue
        query = funcs.get(ast.unparse(body.value.func))
        if not query:
            continue
        m = re.search(
            rf"\bselect\s+([\w,\s]+?)\s+from\s+[\w{{}}]+\.{grain.model}\b",
            ast.get_source_segment(src, query),
            re.I,
        )
        if not m:
            continue
        columns = [c.strip().lower() for c in m[1].split(",")]
        if not set(grain.keys).issubset(columns):
            continue
        indices = ", ".join(f"row[{columns.index(k)}]" for k in grain.keys)
        expr = f"({indices})" if len(grain.keys) > 1 else indices
        name = "_".join(grain.keys)
        for test in methods:
            if [a.arg for a in test.args.args] == ["self", fn.name]:
                return insert_after(
                    src,
                    test,
                    f"""
def test_unique_{name}(self, {fn.name}):
    keys = {{{expr} for row in {fn.name}}}
    assert len(keys) == len({fn.name}), "Expected one row per {", ".join(grain.keys)}"
""",
                )
    return None


def count_patch(src, funcs, grain):
    """Add a distinct count to existing count checks on non-null source IDs."""
    if len(grain.keys) != 1 or "execute_query" not in funcs:
        return None
    key = grain.keys[0]
    rule = re.compile(
        r'output_count = execute_scalar\(conn, db_type, """\n'
        rf"            SELECT COUNT\(\*\) FROM (\w+\.{grain.model})\n"
        r'        """\)'
    )
    for fn in funcs.values():
        if not fn.name.endswith("_row_count"):
            continue
        body = ast.get_source_segment(src, fn)
        match = rule.search(body)
        if not match or not re.search(rf"COUNT\(DISTINCT \w+\.{key}\)", body, re.I):
            continue
        if not re.search(rf"\.{key} IS NOT NULL", body, re.I):
            continue
        if src.count(match[0]) != 1 or not (
            "require(output_count == source_count" in body
            or "require(abs(output_count - source_count) <= tol" in body
        ):
            continue
        return src.replace(
            match[0],
            f'''output_count, unique_count = execute_query(conn, db_type, """
            SELECT COUNT(*), COUNT(DISTINCT {key}) FROM {match[1]}
        """)[0]
        require(output_count == unique_count, "Expected one row per non-null {key}")''',
        )
    return None


def sql_patch(src, funcs, methods, grain):
    model = grain.model
    cols = ", ".join(grain.keys)
    name = "_".join(grain.keys)
    query_model = funcs.get("query_model")
    if query_model and "columns" in [a.arg for a in query_model.args.args]:
        for test in sorted(
            methods, key=lambda t: (t.name != "test_has_rows", t.lineno)
        ):
            args = [a.arg for a in test.args.args]
            if test.decorator_list or args not in (["self"], ["self", "dbt_run"]):
                continue
            if test.name != "test_has_rows" and args == ["self"]:
                continue
            if f'query_model("{model}"' not in ast.get_source_segment(src, test):
                continue
            if len(grain.keys) == 1 and re.search(
                rf'query_model\("{model}",\s*"COUNT\(\*\)",\s*where="{name} IS NULL"',
                src,
            ):
                return insert_after(
                    src,
                    test,
                    f"""
def test_unique_{name}({", ".join(args)}):
    result = query_model("{model}", "COUNT(*) - COUNT(DISTINCT {name})")
    assert result[0][0] == 0, "Expected one row per {name}"
""",
                )
            return insert_after(
                src,
                test,
                f"""
def test_unique_{name}({", ".join(args)}):
    keys = query_model("{model}", "{cols}")
    assert len(set(keys)) == len(keys), "Expected one row per {cols}"
""",
            )
    if "execute_scalar" not in funcs:
        return None
    # Reuse the grader's own schema and connection access. GROUP BY handles
    # nullable key columns identically in both DuckDB and Snowflake.
    lines = src.splitlines(keepends=True)
    for test in sorted(methods, key=lambda t: ("quality" not in t.name, t.lineno)):
        body = "".join(lines[test.lineno - 1 : test.end_lineno])
        relation = re.search(
            rf"\bFROM\s+((?:\{{[A-Z_]+\}}|[a-z_][a-z_0-9]*)\.{model})\b", body, re.I
        )
        if not relation or test.decorator_list:
            continue
        table = relation[1]
        schema_setup = ""
        if table.startswith("{schema}."):
            assignment = re.search(r"schema = (_schema_\w+)\(\)", body)
            if not assignment or assignment[1] not in funcs:
                continue
            schema_setup = "\n    " + assignment[0]
        elif table.startswith("{") and not table.partition("}")[0][1:].isupper():
            continue
        sql = f"""SELECT COUNT(*) FROM (
    SELECT {cols}
    FROM {table}
    GROUP BY {cols}
    HAVING COUNT(*) > 1
) AS duplicate_keys"""
        args = [a.arg for a in test.args.args]
        call = re.search(r"\b(\w+), db_type = (\w+)(\(\))?", body)
        if (
            not call
            and args == ["self"]
            and len(funcs["execute_scalar"].args.args) == 1
        ):
            return insert_after(
                src,
                test,
                f'''
def test_unique_{name}(self):
    duplicates = execute_scalar(f"""
{textwrap.indent(sql, "        ")}
    """)
    assert duplicates == 0, f"Found {{duplicates}} duplicate {cols} keys in {model}"
''',
            )
        if not call:
            continue
        conn, resource, opened = call.groups()
        if opened and (resource != "get_db_connection" or args != ["self"]):
            continue
        if not opened and args not in [[resource], ["self", resource]]:
            continue
        f = "f" if "{" in table else ""
        arglist = ", ".join(args)
        result = f'''duplicates = execute_scalar({conn}, db_type, {f}"""
{textwrap.indent(sql, "    ")}
""")'''
        message = f'f"Found {{duplicates}} duplicate {cols} keys"'
        if "require" in funcs and not test.col_offset:
            result += f"\nrequire(duplicates == 0, {message})"
        else:
            result += f"\nassert duplicates == 0, {message}"
        if opened:
            result = (
                "try:\n"
                + textwrap.indent(result, "    ")
                + f"\nfinally:\n    {conn}.close()"
            )
        return insert_after(
            src,
            test,
            f"""
def test_unique_{name}({arglist}):
    {call[0]}{schema_setup}
{textwrap.indent(result, "    ")}
""",
        )
    return None


def unused_count_patch(src, methods, grain, prompt):
    """Complete an existing key-count test that computes and discards its result."""
    lines = src.splitlines(keepends=True)
    for fn in methods:
        body = "".join(lines[fn.lineno - 1 : fn.end_lineno])
        if "unique" not in fn.name or any(
            isinstance(n, ast.Assert) for n in ast.walk(fn)
        ):
            continue
        pattern = (
            r"SELECT COUNT\(\*\) as total, COUNT\(DISTINCT (\w+)\) as unique_keys\s+"
            rf"FROM \{{[A-Z_]+\}}\.{grain.model}\b"
        )
        m = re.search(pattern, body)
        if not m or lines[fn.end_lineno - 1].strip() != "result = execute_query(query)":
            continue
        col = m[1]
        natural = grain.keys[0]
        if grain.keys != (col,) and not re.search(
            rf"\| {col} \| Surrogate key \(use {natural}\)", prompt, re.I
        ):
            continue
        stop = fn.end_lineno
        if stop < len(lines) and lines[stop].strip() == "# Verify counts match":
            stop += 1
        lines[fn.end_lineno - 1 : stop] = [
            "        total, unique_keys = execute_query(query)[0]\n",
            f'        assert total == unique_keys, "Expected unique, non-null {col} values"\n',
        ]
        return Grain(grain.model, (col,), grain.line), "".join(lines)
    return None


def propose(task, model, key=None):
    src = (task / "tests/test_outputs.py").read_text()
    grain = next((g for g in declarations(task) if g.model == model), None)
    if not grain:
        raise ValueError("No unambiguous grain declaration")
    tree = ast.parse(src)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    methods = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")
    ]
    missing = unused_count_patch(
        src, methods, grain, (task / "instruction.md").read_text()
    )
    if missing and (key is None or key.lower() in missing[0].keys):
        compile(missing[1], "test_outputs.py", "exec")
        return missing[0], src, missing[1]
    if key is not None and key.lower() not in grain.keys:
        raise ValueError("The modified column differs from the declared key")
    name = "_".join(grain.keys)
    if any(t.name == "test_unique_" + name for t in methods):
        raise ValueError("Named test already exists")
    patched = (
        row_patch(src, funcs, methods, grain)
        or count_patch(src, funcs, grain)
        or sql_patch(src, funcs, methods, grain)
    )
    if not patched:
        raise ValueError("No supported fixture or query")
    compile(patched, "test_outputs.py", "exec")
    return grain, src, patched


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path)
    parser.add_argument("model", nargs="?")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--key", help="Require a matching key column in the inferred grain"
    )
    args = parser.parse_args()
    if args.model is None:
        print(json.dumps([vars(g) for g in declarations(args.task)], indent=2))
        return
    try:
        grain, src, patched = propose(args.task, args.model, args.key)
    except ValueError as err:
        parser.error(str(err))
    if args.output:
        with args.output.open("x") as out:
            out.write(patched)
    file = f"tasks/{args.task.name}/tests/test_outputs.py"
    print(
        "".join(
            difflib.unified_diff(
                src.splitlines(True), patched.splitlines(True), "a/" + file, "b/" + file
            )
        ),
        end="",
    )


if __name__ == "__main__":
    main()
