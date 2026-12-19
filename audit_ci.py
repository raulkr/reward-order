"""Exhaust the 4,096 canonical subsets for the published CI fixture, in process."""
from collections import defaultdict
from pathlib import Path
import json
import runpy
from reward_order import check, read

root = Path(__file__).resolve().parent
task = root/'tasks/ci-budget'
score = runpy.run_path(str(task/'tests/grade.py'))['score']
data = read(task/'environment/release.json')
spec = read(root/'checks/ci-budget.json')

def main():
    # Independent fixture-specific check. Prerequisites, costs and risk masks are
    # written explicitly, so changes to the input require a conscious review.
    names = ['smoke','db','upgrade','sync','roundtrip','csv','export','editor','replica','resume','index','rollback']
    assert set(names) == set(data['suites'])
    costs = [2,3,4,4,5,3,2,4,5,4,3,4]
    masks = [1,2,130,36,88,72,16,3072,2052,288,768,1026]
    weights = [4,8,9,6,5,7,3,10,4,3,6,5]
    records = []
    for mask in range(1 << len(names)):
        ids = [i for i in range(len(names)) if mask & (1 << i)]
        plan = [names[i] for i in ids]
        ok = 0 in ids and sum(costs[i] for i in ids) <= 18
        if 1 not in ids and {2,3,8,11}.intersection(ids):
            ok = False
        covered = 0
        for i in ids:
            covered |= masks[i]
        points = sum(w for i,w in enumerate(weights) if covered & (1 << i))
        records.append((plan,points if ok else 0))
    maximum = max(v for _,v in records)
    errors = []
    groups = defaultdict(set)
    for plan, points in records:
        reward = score(plan, data)
        groups[points].add(reward)
        if abs(reward - points/maximum) > 1e-9:
            errors.append({'plan':plan, 'expected':points/maximum, 'actual':reward})
    levels = sorted(groups)
    inversions = [(a,b) for a,b in zip(levels,levels[1:]) if max(groups[a]) >= min(groups[b])]
    ties = [v for v,values in groups.items() if len(values) > 1]
    # Deliberately flawed scoring policies for sensitivity checks.
    def mutant(plan, policy):
        reward = score(plan, data)
        if policy == 'pass-any-feasible':
            return float(reward > 0)
        if policy == 'only-one-gold':
            return float(plan == spec['cases']['best']['report'])
        if policy == 'double-count-overlap' and reward:
            points = sum(data['weights'][r] for n in plan for r in data['suites'][n]['covers'])
            return min(points / maximum, 1)
        return reward
    cases = spec['cases']
    mutations = {policy: check(spec,{k:mutant(v['report'],policy) for k,v in cases.items()})
                 for policy in ['pass-any-feasible','only-one-gold','double-count-overlap']}
    output = dict(subsets=len(records), feasible=sum(v>0 for _,v in records),
                  maximum=maximum, optima=[p for p,v in records if v==maximum],
                  levels_including_zero=len(levels), mismatches=len(errors), examples=errors[:3],
                  unequal_ties=ties, nonincreasing_adjacent_levels=inversions, artificial_mutations=mutations)
    print(json.dumps(output, indent=2))
    return int(bool(errors or ties or inversions or any(not m['failures'] for m in mutations.values())))

if __name__ == '__main__':
    raise SystemExit(main())
