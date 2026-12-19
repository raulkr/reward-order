"""Evaluate how the comparison treats identical decimal increments across fields."""
import json
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "/tests")
from test_scoring import compare_float

def accepts(base, delta):
    try:
        compare_float({"amount": str(base + delta)}, float(base), "amount", "fixture")
        return True
    except AssertionError:
        return False

cases = json.loads(Path("/tests/expected.json").read_text())["cases"]
values = [Decimal(str(value)) for row in cases.values() for value in row["fields"].values()]
assert values
def tally(data):
    return {step: sum(accepts(x, Decimal(step)) for x in data)
            for step in ("0.00", "0.01", "0.02")}

print(json.dumps({
    "field_count": len(values),
    "accepted_count": tally(values),
    "synthetic_one_hundredth": {base: accepts(Decimal(base), Decimal("0.01"))
                                for base in ("1.00", "2.00", "10.00", "100.00")}
}))
