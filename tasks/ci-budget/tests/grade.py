"""The verifier uses a reviewed upper bound for this one fixed instance."""
MAX_WEIGHT = 53

def score(plan, data):
    suites = data['suites']
    if not isinstance(plan, list) or not all(isinstance(n, str) for n in plan):
        return 0.0
    chosen = set(plan)
    if len(chosen) != len(plan) or chosen - suites.keys():
        return 0.0
    if not chosen.issuperset(data['mandatory']):
        return 0.0
    minutes = 0
    covered = set()
    for name in chosen:
        test = suites[name]
        if not chosen.issuperset(test.get('requires', [])):
            return 0.0
        minutes += test['minutes']
        covered.update(test['covers'])
    if minutes > data['minutes']:
        return 0.0
    return sum(data['weights'][name] for name in covered) / MAX_WEIGHT
