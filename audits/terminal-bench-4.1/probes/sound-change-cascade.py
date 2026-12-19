"""Compare exact matches with the reward on full, permuted and partial cascades."""
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, "/tests")
from apply import load_rules, apply_cascade

def count(path, rules):
    pairs = [row.split("\t") for row in path.read_text().splitlines() if row]
    return sum(apply_cascade(proto, rules) == child for proto, child in pairs), len(pairs)

root = Path("/tests")
ordered = load_rules(root/"ground_truth_rules.json", root/"ground_truth_ordering.txt")
def grade(selected, reverse_file=False):
    rules = Path("/app/rules.json")
    ordering = Path("/app/ordering.txt")
    rules.write_text(json.dumps(selected[::-1] if reverse_file else selected))
    ordering.write_text("".join(r["name"]+"\n" for r in selected))
    restored = load_rules(rules, ordering)
    assert restored == selected
    subprocess.run(["bash", "/tests/test.sh"], capture_output=True, check=True, timeout=100)
    return {"reward": float(Path("/logs/verifier/reward.txt").read_text()),
            "train_matched_total": count(root/"train.tsv", restored),
            "heldout_matched_total": count(root/"hidden_test.tsv", restored)}
print(json.dumps({"reference":grade(ordered), "reversed_storage":grade(ordered,True),
                  "first_half":grade(ordered[:len(ordered)//2]),"omit_last":grade(ordered[:-1])}))
