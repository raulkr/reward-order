"""Join the recorded trials to source pins and explicit review decisions."""

from collections import Counter
import json
from pathlib import Path

DATASET = "reasoning-gym/reasoning-gym-easy"
PIN = "1e82e6a129de757f0cdca355db373131c5b5dc9d9bf03d1ceabea67fde5e57a9"
COMMIT = "e6afae9dd186f1590addfc58262f6d8fad031ba6"
SOURCE = "37db108843a49bb31a592e37a75e2c40dc3f9749"
REPO = "https://github.com/open-thought/reasoning-gym"
EXPLANATIONS = {
    "letter_jumble": (
        "gap",
        "words",
        "A correct sentence followed by extra words received full credit. The edit counts extra positions against the score.",
        None,
    ),
    "word_sorting": (
        "gap",
        "words",
        "The sorted list plus an extra or duplicate word received full credit. The edit counts extra positions against the score.",
        None,
    ),
    "game_of_life": (
        "gap",
        "grid",
        "An extra row or cell received full credit. A JSON object raised KeyError and produced no reward file. Reversing this symmetric grid preserved the values. PR 588 changes the same function and also handles missing keys.",
        588,
    ),
    "game_of_life_halting": (
        "upstream_fixed",
        None,
        "The opposite Boolean and five other nonempty strings passed on PyPI 0.1.25. Main already rejects them following PR 561.",
        561,
    ),
    "group_anagrams": (
        "expected",
        None,
        "The task allows the outer groups in any order.",
        None,
    ),
    "jugs": (
        "expected",
        None,
        "Repeating the final move leaves the target satisfied. The task asks for a solution, with no optimality constraint.",
        None,
    ),
    "palindrome_partitioning": (
        "expected",
        None,
        "The partition set is unchanged. The task permits arbitrary order and the scorer compares sets.",
        None,
    ),
    "decimal_arithmetic": (
        "expected",
        None,
        "Dropping the final digit fell within the scorer’s documented absolute tolerance.",
        None,
    ),
    "number_format": (
        "inconclusive",
        None,
        "One fewer decimal place changed the number slightly within the scorer’s explicit tolerance. The prompt asks to pick the largest candidate.",
        None,
    ),
    "fraction_simplification": (
        "gap",
        "fraction",
        "A correct LaTeX fraction followed by an extra arithmetic term received full credit. Requiring a complete match rejects that expression.",
        None,
    ),
    "gsm_symbolic": (
        "gap",
        "gsm",
        "Negating the positive result still earned full credit. The edit preserves the minus sign. It keeps the existing policy of extracting the first number. PR 603 edits the same parser for thousands separators.",
        603,
    ),
    "time_intervals": (
        "gap",
        "time",
        "A fourth time field received full credit. Recomputing the duration exposed a reference one millisecond short. The generator edit corrects new examples. The frozen Harbor answer remains unchanged. PR 619 separately addresses weekday parsing.",
        619,
    ),
    "sokoban": (
        "inconclusive",
        None,
        "An unused trailing character left the final board solved. The prompt gives an example but does not explicitly forbid ignored inputs.",
        None,
    ),
}


def read(name):
    return json.loads(Path(f"{name}.json").read_text())


def build():
    sample = read("sample")
    runs = {name: read(name) for name in ("release", "main", "words", "local")}
    data = {}
    for key, pin in sample.items():
        name = pin["name"]
        current = pin["main"]
        status, patch, notes, related = EXPLANATIONS.get(
            name,
            ("no_flag", None, "No flagged behavior under the tested changes.", None),
        )
        trials = {kind: run[key]["scores"] for kind, run in runs.items()}
        assert all(
            scores["reference"] == scores["padding"] == 1 for scores in trials.values()
        )
        assert len({tuple(scores) for scores in trials.values()}) == 1
        assert all(runs[k][key]["shape"] == pin[k]["body"] for k in ("release", "main"))
        assert bool(runs["release"][key]["flags"] or runs["main"][key]["flags"]) == (
            name in EXPLANATIONS
        )
        data[key] = {
            "name": name,
            "id": key,
            "hub_task_sha256": pin["sha256"],
            "release_shape": pin["release"]["body"],
            "main_shape": current["body"],
            "source": f'{REPO}/blob/{COMMIT}/{current["file"]}#L{current["line"]}',
            "instruction": f"https://github.com/harbor-framework/harbor-datasets/blob/{SOURCE}/datasets/reasoning-gym/easy/{key}/instruction.md",
            "review": notes,
            "status": status,
            "related_pr": f"{REPO}/pull/{related}" if related else None,
            "patch": patch,
            "repair_method": (
                "generated" if patch == "words" else "manual" if patch else None
            ),
            "release_flags": runs["release"][key]["flags"],
            "main_flags": runs["main"][key]["flags"],
            **trials,
        }
    assert (
        len(data)
        == len({r["main_shape"] for r in data.values()})
        == len({r["release_shape"] for r in data.values()})
        == 35
    )
    summary = {
        "review": dict(Counter(x["status"] for x in data.values())),
        "run_counts": {k: sum(len(row[k]) for row in data.values()) for k in runs},
        "missing_reward": {
            k: sum(v is None for row in data.values() for v in row[k].values())
            for k in runs
        },
        "flags": {
            k: sum(bool(row[k + "_flags"]) for row in data.values())
            for k in ("release", "main")
        },
        "reduced_full_credit": {
            k: sum(
                v == 1 and row[k][op] is not None and row[k][op] < 1
                for row in data.values()
                for op, v in row["main"].items()
            )
            for k in ("words", "local")
        },
    }
    return {
        "dataset": DATASET,
        "digest": PIN,
        "pypi": "0.1.25",
        "commit": COMMIT,
        "summary": summary,
        "tasks": data,
        "time_before": read("time-before"),
        "time_after": read("time-after"),
    }


if __name__ == "__main__":
    result = build()
    Path("results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))
