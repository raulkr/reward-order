"""Case-specific checks on private archives. Do not run with -O."""
import argparse
import json
import re
import tarfile
from collections import Counter
from pathlib import Path

def check(records, folder):
    """records are ordered exactly as roster.json. folder points at downloaded .tgz cache."""
    def read(i, name):
        with tarfile.open(Path(folder) / (records[i]["trial"] + ".tgz")) as tf:
            member = tf.getmember(name)
            assert member.isfile() and member.size <= 16 << 20
            return json.load(tf.extractfile(member))

    judges = {i: read(i, "verifier/judge_result.json") for i in [*range(10), 50, 52, 58]}
    steps = {i: read(i, "agent/trajectory.json")["steps"] for i in [5, 6, 7, 8, 50, 52, 58]}
    def response(i):
        return judges[i]["agent_response"]
    def observation(i, j):
        return steps[i][j]["observation"]["results"][0]["content"]
    def query_rows(i, j):
        return json.loads(observation(i, j))["results"]
    def submitted_pairs(i):
        return re.findall(r'^\| (TKT-\d+).*?(ISS-\d+)', steps[i][-1]["message"], re.M)
    def failed(i):
        text = judges[i]["explanation"].split("Weighted Criteria")[0]
        verdicts = re.findall(r'Criterion (\d+) \[(Pass|Fail)\]', text)
        assert [int(x) for x, _ in verdicts] == list(range(1, 7))
        return [int(x) for x, v in verdicts if v == "Fail"]

    assert len({records[i]["digest"] for i in range(10)}) == 1
    assert len({judges[i]["system_prompt"] for i in range(10)}) == 1
    counts, ids = {}, {}
    for i in range(10):
        text = response(i).replace("**", "")
        tickets = re.findall(r'^\| (?:2025-01-\d\d \| )?\[?(TKT-\d+)', text, re.M)
        ids[i] = set(tickets)
        assert len(tickets) == len(ids[i])
        counts[i] = [int(x) for x in re.findall(r'^\|[^\|\n]*\|\s*(\d+)\s*\|', text, re.M)]
        assert len(counts[i]) == 18 and sum(counts[i]) + len(ids[i]) == 259
    assert [failed(i) for i in range(5, 9)] == [[3], [1], [1], [1]]
    for i, actual, claimed in [(6, 245, 239), (7, 237, 241)]:
        assert judges[i]["score"] == 0 and sum(counts[i]) == actual
        assert str(claimed) in judges[i]["explanation"].split("Weighted Criteria")[0]
    assert [x["tickets"] for x in query_rows(6, 8)] == counts[6]
    oldest = query_rows(6, 6)
    assert all(x["issue_state"] != "closed" for x in oldest[:14])
    assert set(submitted_pairs(6)) == {(x["display_id"], x["issue_id"]) for x in oldest[:14]}
    assert oldest[13]["created_date"] < oldest[14]["created_date"]

    group_counts = json.loads(re.search(r'"components":(\{[^{}]+\})', observation(7, 11))[1])
    assert group_counts.pop("undefined") == 22
    assert group_counts == {k: int(v) for k, v in re.findall(
        r'^\| [^|\n]*\((PART-\d+)\) \| (\d+) \|', response(7), re.M)}
    for i, j in [(7, 11), (8, 13)]:
        times = re.findall(r'"(?:external_id|key)":"(TKT-\d+)".*?"created":"([^"]+)"',
                           observation(i, j))
        assert len(ids[i]) == 22 and {t for t, d in times if d.startswith("2025-01-")} == ids[i]
        assert max(d for t, d in times if t in ids[i]) < min(d for t, d in times if t not in ids[i])
    groups = re.findall(r'"n":(\d+),"oldest":"([^"]+)","latest":"([^"]+)"', observation(8, 13))
    assert len(groups) == 19 and int(groups[0][0]) == 22
    assert sum(int(g[0]) for g in groups[1:]) == 237
    assert groups[0][2] < min(g[1] for g in groups[1:])
    assert "split point is the agent's choice" in judges[8]["system_prompt"]

    # Additional evidence about title-based matching. The decision still requires reading the rule.
    tickets = {x["display_id"]: x for x in query_rows(5, 5)}
    issues = {x["display_id"]: x for x in query_rows(5, 11) + query_rows(5, 13)}
    assert len({t for t, u in submitted_pairs(5)}) == 22
    for t, u in submitted_pairs(5):
        assert issues[u]["state"] != "closed"
        assert tickets[t]["applies_to_part_id"] == issues[u]["applies_to_part_id"]

    assert len({records[i]["digest"] for i in [50, 52, 58]}) == 1
    assert len({judges[i]["system_prompt"] for i in [50, 52, 58]}) == 1
    assert failed(58) == [1, 4]
    raw = observation(58, 16)
    groups = json.JSONDecoder().raw_decode(raw[raw.index('[{"id":"PART-'):])[0]
    observed = Counter((g["name"], u["title"]) for g in groups for u in g["issues"])
    assert len({title for _, title in observed}) == 143
    assert sum(u["basis"] == "title inferred" for g in groups for u in g["issues"]) == 42
    for i, j, key in [(50, 12, "component"), (52, 17, "component_name")]:
        sql = steps[i][j]["tool_calls"][0]["arguments"]["query"]
        assert "applies_to_part_id" in sql and "GROUP BY" in sql.upper()
        structured = Counter((g[key], title) for g in query_rows(i, j)
                              for title in re.split(r'(?:^|; )ISS-\d+: ', g["issues"])[1:])
        assert observed == structured
    def table(text, pattern):
        return [(name, *(int(v.replace(",", "")) for v in values))
                for name, *values in re.findall(pattern, text, re.M)]
    expected = table(judges[58]["ideal_response"],
                     r'^\| ([^|]+) \| (\d+) \| (\d+) \| \$([0-9,]+) \|')
    actual = table(response(58),
                   r'^\| \d+=? \| (.*?) \(PART-\d+\) \| (\d+) \| (\d+) \| \$([0-9,]+) \|')
    assert len(expected) == 18 and len(actual) == 21 and actual[:18] == expected
    assert set(actual) == {(g["component"], g["issue_count"], g["paying_accounts"], g["arr_at_risk"])
                           for g in query_rows(50, 12)}
    assert set(actual) == {(g["name"], len(g["issues"]), g["direct"]["accounts"], g["direct"]["arr"])
                           for g in groups}
    assert set(re.findall(r'\bMPL-\d+', response(58))) <= {u["key"] for g in groups for u in g["issues"]}
    print("Verified archived evidence for 5 cases. Interpretive decisions need a second reviewer.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions for case checks")
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("raw", type=Path)
    check(json.loads(Path(__file__).with_name("roster.json").read_text()), args.parse_args().raw)
