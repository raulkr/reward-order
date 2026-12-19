"""Run the project's generic checker on the six full-grader experiments."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1]))
from reward_order import check

# These are review judgments for the submitted examples, not official labels.
# Each key is a path through the raw grader observations.
TARGETS = {
    "music-harmony": [
        (("results","Chorale.musicxml"),1),
        (("results","Metamorphosis.musicxml"),1),
        (("results","Variation.musicxml"),1)],
    "fin-saccr-rwa": [(("reference",),1), (("title_spaces",),1),
                      (("titles_restored",),1), (("capital_plus_two_percent",),0)],
    "cargo-flight-dispatch": [(("reference",),1), (("incorrect_total",),0), (("stale_cargo",),0)],
    "photonic-waveguide-routing": [(("layout","reference"),1), (("layout","boundary"),1)],
    "telecom-entity-resolution": [(("reference",),1), (("reorder_relabel",),1),
                                  (("split_into_singletons",),0)],
    "sound-change-cascade": [(("reference",),1), (("reversed_storage",),1),
                             (("first_half",),0), (("omit_last",),1)],
}

def compare(raw):
    cases, observed = {}, {}
    for task, rows in TARGETS.items():
        for keys, expected in rows:
            value = raw[task]
            for key in keys:
                value = value[key]
            name = "/".join((task, *keys))
            cases[name] = {"expected":expected,"reason":DESCRIPTIONS[task]["claim"]}
            observed[name] = value["reward"]
    return check({"cases":cases},observed)

DESCRIPTIONS = json.loads((ROOT/"results.json").read_text())["tasks"]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", type=Path, help="Path to complete reproduce.py --out file")
    opt = parser.parse_args()
    rows = (json.loads(opt.rerun.read_text()) if opt.rerun else
            {name:d["observed"] for name,d in DESCRIPTIONS.items()})
    print(json.dumps(compare(rows),indent=2))
