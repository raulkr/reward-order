"""Check rounded-down millisecond components against integer elapsed time.

Regenerate examples from the same seed, then generate a separate time-only sample.
This uses the package generator. Neither run edits the frozen Harbor fixture.
"""

from datetime import datetime, timedelta
import json
from pathlib import Path

import reasoning_gym


def elapsed_ms(metadata):
    start = datetime.fromisoformat(metadata["start_time"])
    finish = datetime.fromisoformat(metadata["end_time"])
    return (finish - start) // timedelta(milliseconds=1)


def parse_ms(text):
    hours, minutes, seconds_ms = text.split(":")
    seconds, milliseconds = seconds_ms.split(".")
    return (
        3600000 * int(hours)
        + 60000 * int(minutes)
        + 1000 * int(seconds)
        + int(milliseconds)
    )


def run():
    (root,) = [
        p.parent
        for p in Path("/tasks").glob("*/tests/dataset_name.txt")
        if p.read_text().strip() == "time_intervals"
    ]
    params = json.loads((root / "dataset_params.json").read_text())
    stored = json.loads((root / "entry_data.json").read_text())
    new = reasoning_gym.create_dataset("time_intervals", **params)[
        stored["metadata"]["source_index"]
    ]
    assert new["question"] == stored["question"]
    assert elapsed_ms(new["metadata"]) == elapsed_ms(stored["metadata"])
    errors = []
    ds = reasoning_gym.create_dataset(
        "time_intervals", size=100, seed=42, task_types=["time_ms"]
    )
    for e in ds:
        errors.append(parse_ms(e["answer"]) - elapsed_ms(e["metadata"]))
    print(
        json.dumps(
            {
                "question_reproduced": True,
                "stored_ms_error": parse_ms(stored["answer"])
                - elapsed_ms(stored["metadata"]),
                "regenerated_ms_error": parse_ms(new["answer"])
                - elapsed_ms(new["metadata"]),
                "additional_generated_entries": len(errors),
                "errors": {str(k): errors.count(k) for k in sorted(set(errors))},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    run()
