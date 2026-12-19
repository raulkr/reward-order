"""Check bounded rewards and relationships between labeled submissions. No dependencies."""
import argparse
import json
from math import isfinite
from pathlib import Path
import sys

def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON key')
    return result

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique)

def unit(v):
    return type(v) in (int, float) and 0 <= v <= 1 and isfinite(v)

def check(spec, observed, tolerance=1e-9):
    if not unit(tolerance):
        raise ValueError('tolerance must be in [0,1]')
    cases = spec['cases']
    if not isinstance(cases, dict) or not cases or not isinstance(observed, dict):
        raise ValueError('expected nonempty cases and a map of scores')
    if set(cases) != set(observed):
        raise ValueError('missing or unexpected observations')
    failures = []
    checks = 0
    referenced = set()
    for key, case in cases.items():
        actual = observed[key]
        if not unit(actual):
            raise ValueError(f'{key}: missing, nonfinite or out of bounds')
        if 'expected' in case:
            want = case['expected']
            if not unit(want):
                raise ValueError(f'{key}: invalid target')
            checks += 1
            referenced.add(key)
            if abs(actual - want) > tolerance:
                failures.append(dict(case=key, expected=want, actual=actual, reason=case.get('reason')))
    for left, op, right in spec.get('relations', []):
        if op not in ('=', '>', '<') or left == right:
            raise ValueError('invalid relation')
        checks += 1
        referenced.update([left, right])
        delta = observed[left] - observed[right]
        if not {'=': abs(delta) <= tolerance, '>': delta > tolerance, '<': delta < -tolerance}[op]:
            failures.append(dict(relation=[left,op,right], scores=[observed[left], observed[right]]))
    if referenced != set(cases):
        raise ValueError('unconstrained case')
    return dict(cases=len(cases), checks=checks, passed=checks-len(failures), failures=failures)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec')
    parser.add_argument('observed')
    parser.add_argument('--tolerance', type=float, default=1e-9)
    args = parser.parse_args()
    try:
        result = check(read(args.spec), read(args.observed), args.tolerance)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, AttributeError) as err:
        print(json.dumps({'error':str(err)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return int(bool(result['failures']))

if __name__ == '__main__':
    raise SystemExit(main())
