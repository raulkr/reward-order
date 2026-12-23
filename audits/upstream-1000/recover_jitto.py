"""Recover the reviewed Jitto DuckDB overlays from nine pinned archives.

Use the replay-84 folder on sys.path. No archived commands are executed.
The pins bind each literal transformation to a reviewed trace. Omit writes
to the alternate backend, shell settings, exploratory output and dbt cache.
"""
from hashlib import sha256
from pathlib import Path
import ast
import json
import re
import shlex
import tarfile

import jitto

PINS = {
    '1be8771fca871b5f3b8891263da0686a8fe8f576e15f48cecc8b118e635446c9': 'cart-0',
    'da36c6b0c952c73127ce958ff6e1450c7074a93c745b45ee22799164f35f9cf4': 'cart-1',
    '18ab5f678040fb1652292c93184217a6875e6ca432cdb985734d035ae7c8c609': 'cart-2',
    'def1c5803925c5624ecd159e8486c3381315ad51703c6528f1fa10e9f6942d0f': 'supplier-0',
    'f622ed6e300fbdadf5a0cf3e13c69ebc0c4760fbe3ff98eb45bb2216fe2d0477': 'supplier-1',
    'dfa16175dc515ee2b4e111b0152c5cdcd70781fb551b7a2d24343aabddd9cecd': 'supplier-2',
    '6f509eae14aabb1b9a4a53e951b2904d0221efd435f2e484beaa3ad10acfba5f': 'fifo-0',
    '650ecfee6ba75aecba11bd9c27190a20de5fd3652be8b6a68274f46231c79fbd': 'fifo-1',
    '26a053220954d8e9bc3625a16583b47179ae2edda6c0c0a3fa214f98f6be93dc': 'fifo-2',
}


def cart(archive, which):
    plan = jitto.plan(archive)
    # Six complete DuckDB writes followed by two edits for cart-0 only.
    # Trailing sed operations via $S all target the alternate backend.
    files = jitto.direct(plan[:6])
    if len(files) != 6:
        raise ValueError('Incomplete project')
    mart = jitto.DBT_ROOT + '/models/marts/ecommerce/mart_ecommerce__recovery_scorecard.sql'
    if which == 'cart-0':
        for name in (jitto.DBT_ROOT + '/macros/calculate_recovery_priority.sql', mart):
            text = files[name]
            text = text.replace('round(\n', '(\n', 1).replace('        ), 2\n    )', '        )\n    )')
            text = text.replace('    (\n        (\n', '    (\n', 1).replace('        )\n    )', '    )')
            files[name] = '\n'.join(line[4:] if line.strip().startswith(('least(', '+ least('))
                                    else line for line in text.split('\n'))
    elif which == 'cart-2':
        # The old adapter's sed regex skips shell tokens with embedded quotes.
        command = list(jitto.calls(archive))[6]['arguments']['command'].split(';')[1]
        program = shlex.split(command)[2]
        if not (program.startswith('1i ') and program.endswith('\\n')):
            raise ValueError('Unexpected literal insertion')
        files[mart] = program[3:-2] + '\n\n' + files[mart]
    return files


def replacement_args(body):
    """Read literal substitution pairs, without interpreting the source program."""
    return [[ast.literal_eval(arg) for arg in line.value.args]
            for line in ast.parse(body).body if isinstance(line, ast.Assign)
            and isinstance(line.value, ast.Call) and isinstance(line.value.func, ast.Attribute)
            and line.value.func.attr == 'replace']


def apply_subs(files, edit):
    _, _, script, name = shlex.split(edit[2])
    target = jitto.path_at(edit[1], name)
    for sub in script.split('; '):
        _, old, new, _ = sub.split('/')
        count = 0
        lines = files[target].splitlines(keepends=True)
        for i, line in enumerate(lines):
            if old.startswith('^') and not line.startswith(old[1:].rstrip('$')):
                continue
            if old.endswith('$') and not line.rstrip('\n').endswith(old[:-1].lstrip('^')):
                continue
            after = line.replace(old.lstrip('^').rstrip('$'), new, 1)
            if after != line:
                lines[i] = after
                count += 1
        if count != 1:
            raise ValueError('Unexpected substitution count')
        files[target] = ''.join(lines)


def fifo(archive, which):
    plan = jitto.plan(archive)
    files = jitto.direct([op for op in plan if op[0] == 'write'])
    prefix = jitto.DBT_ROOT + '/models/marts/inventory/'
    edits = [op[2] for op in plan if op[0] == 'python']
    subs = [op for op in plan if op[0] == 'sed']
    if which in ('fifo-0', 'fifo-2'):
        # These traces copy all seven temporary SQL models to both projects.
        n = 6 if which == 'fifo-0' else 13
        body = list(jitto.calls(archive))[n]['arguments']['command']
        docs = re.findall(r"cat > ([A-Za-z_]+\.sql) <<'EOF'\n(.*?)^EOF$", body, re.M | re.S)
        files.update({prefix + name: value for name, value in docs})
        if len(files) != 8 or len(docs) != 7:
            raise ValueError('Missing SQL model or profile')
    if which == 'fifo-0':
        args, = replacement_args(edits[1])
        key = prefix + 'fifo_cogs_monthly.sql'
        if args[0] not in files[key]:
            raise ValueError('Missing date formatting expression')
        files[key] = files[key].replace(*args)
    elif which == 'fifo-1':
        # The recorded valuation edit indents the final SELECT and wraps it
        # in a CTE. Subsequent replacements fix the comma and staging types.
        key = prefix + 'ending_inventory_valuation.sql'
        _, change, _ = replacement_args(edits[0])
        text = files[key].replace(*change)
        start = text.index('final as (')
        lines = []
        for n, line in enumerate(text[start:].split('\n')):
            if n >= 4 and line.startswith('order by'):
                break
            lines.append('    ' + line if n >= 4 and line.strip() else line)
        text = text[:start] + '\n'.join(lines).rstrip()
        text += '\n\n)\n\nselect * from final\norder by warehouse_id, category_name, sku\n'
        apply_subs(files, subs[0])
        comma, stage = replacement_args(edits[1])
        files[key] = text.replace(*comma)
        key = prefix + 'stg_fifo_transactions.sql'
        files[key] = files[key].replace(*stage)
        # Only the edited version of this image-provided profile is needed.
        # Use the direct readback before the first dbt status line.
        with tarfile.open(archive, 'r:gz') as tf:
            steps = json.load(tf.extractfile('agent/trajectory.json'))['steps']
        step, = [s for s in steps if s['step_id'] == 18]
        profile = step['observation']['results'][0]['content'].split('\x1b', 1)[0]
        if not profile.startswith('retail_dw_master:\n') or profile.count('\n') != 7:
            raise ValueError('Unexpected profile readback')
        files[jitto.DBT_ROOT + '/profiles.yml'] = profile
        if len(files) != 13:
            raise ValueError('Incomplete FIFO project')
    else:
        # The final trace recorded a list of literal string pairs for each
        # model and three line substitutions before recopying the files.
        trees = [line.value for line in ast.parse(edits[1]).body if isinstance(line, ast.Expr)]
        if len(trees) != 7:
            raise ValueError('Unexpected replacement list')
        for call in trees:
            name, pairs = map(ast.literal_eval, call.args)
            key = prefix + name
            for old, new in pairs:
                if old not in files[key]:
                    raise ValueError('Missing literal decimal edit')
                files[key] = files[key].replace(old, new)
        for _, _, edit in subs:
            apply_subs(files, ['sed', prefix, edit])
    return files


def recover(archive: Path, dest: Path):
    which = PINS[sha256(archive.read_bytes()).hexdigest()]
    if which.startswith('cart-'):
        files = cart(archive, which)
    elif which.startswith('supplier-'):
        ops = jitto.plan(archive)
        files = jitto.direct([op for op in ops if op[0] == 'write'])
        if which == 'supplier-0':
            # The recorded shell assigns P then changes directory via $P.
            # replay-84's literal cwd parser misses that variable expansion.
            cmd = list(jitto.calls(archive))[7]['arguments']['command']
            if 'P=/app/dbt_project;' not in cmd or '; cd $P' not in cmd:
                raise ValueError('Missing supplier directory assignment')
            files = {'/app/dbt_project/' + name.removeprefix(jitto.DBT_ROOT + '/'): text
                     for name, text in files.items()}
        if len(files) != 13 or any(not k.startswith('/app/dbt_project/') for k in files):
            raise ValueError('Incomplete supplier project')
        if which == 'supplier-2':
            edit, = [op for op in ops if op[0] == 'sed']
            _, _, script, name = shlex.split(edit[2])
            target = jitto.path_at(edit[1], name)
            for sub in script.split('; '):
                _, old, new, _ = sub.split('/')
                if files[target].count(old) != 1:
                    raise ValueError('Ambiguous cast replacement')
                files[target] = files[target].replace(old, new)
    else:
        files = fifo(archive, which)
    jitto.dump(files, dest)
