"""Build one offline-capable HTML page. Only the static record filter needs JS."""

from collections import defaultdict
from html import escape

from report import CODE, OUT, ROOT, assemble, write


def esc(s):
    return escape(str(s), quote=True)


def anchor(url, label):
    return f'<a href="{esc(url)}">{esc(label)}</a>' if url else ""


def num(n):
    if n is None:
        return "—"
    if n == 0 or n == 1:
        return str(int(n))
    return str(n) if abs(n - 1) < 0.0001 else f"{n:.5g}"


LABELS = {
    "gap": "Confirmed gap",
    "reference": "Reference failed",
    "no_flag": "No flag",
    "inconclusive": "Inconclusive",
    "upstream_fixed": "Fixed upstream",
    "expected": "Expected behavior",
    "unverified": "Unverified",
}
EDITS = {
    "omit": "Remove one output column when all candidate tables are empty",
    "collapse": "Replace every value with the column minimum",
    "double": "Duplicate one entire output row",
    "pair": "Replace the maximum key with the minimum",
    "empty": "Remove all output rows",
}


def table(head, rows):
    return (
        '<div class="table"><table><thead><tr>'
        + "".join("<th>" + esc(t) + "</th>" for t in head)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join("<td>" + esc(t) + "</td>" for t in row) + "</tr>"
            for row in rows
        )
        + "</tbody></table></div>"
    )


def data_detail(r):
    ev = r["evidence"]
    records = []
    model = ev["hub"].get("model") or ev.get("mainrun", {}).get("model")
    texts = []
    if model:
        texts.append("SQL model <code>" + esc(model) + "</code>.")
    for version, label in [
        ("hub", "Harbor"),
        ("follow", "Follow-up"),
        ("mainrun", "Upstream"),
        ("fixrun", "Patched"),
        ("project_fix", "Project fix"),
    ]:
        if version not in ev:
            continue
        v = ev[version]
        for op in ["reference", "collapse", "double", "pair", "omit", "empty"]:
            x = v.get(op)
            if not x:
                continue
            if (
                op == "reference"
                and version == "follow"
                and x == ev["hub"].get("reference")
            ):
                continue
            if op in EDITS:
                note = (
                    EDITS[op]
                    + (
                        " in <code>" + esc(v.get("key")) + "</code>"
                        if v.get("key") and op in ("collapse", "pair")
                        else ""
                    )
                    + "."
                )
                if note not in texts:
                    texts.append(note)
            counts = v.get("before", {}) if op == "reference" else x.get("after", {})
            score = (
                num(x.get("reward")) if op == "reference" or x.get("applied") else "—"
            )
            records.append(
                [label, op, num(counts.get("rows")), num(counts.get("distinct")), score]
            )
    intro = " ".join(texts)
    return (
        '<p style="overflow-wrap:anywhere">'
        + intro
        + "</p>"
        + table(["Version", "Input", "Rows", "IDs¹", "Score"], records)
        + '<p class="note">¹ Distinct values of the changed key, when measured. Dashes indicate unavailable measurements.</p>'
    )


def record(r):
    e = r["evidence"]
    gym = r["benchmark"] == "Reasoning Gym"
    name = r["name"].replace("_", " ").replace("-", " ").capitalize()
    if gym:
        cols = ["release", "main"] + (["local"] if r["method"] else [])
        extra = table(
            ["Input", "PyPI", "Upstream"] + (["Patched"] if r["method"] else []),
            [
                [op.replace("_", " "), *(num(e[k][op]) for k in cols)]
                for op in e["release"]
            ],
        )
        extra += '<p class="note">A dash means the verifier wrote no score. Full precision is available in the JSON.</p>'
    else:
        extra = data_detail(r)
    status = r["status"]
    link = anchor(r["pr"], "Proposed fix ↗")
    if not link and r["method"]:
        link = anchor(
            CODE.replace("/tree/", "/blob/")
            + (
                "/reasoning/" + e["patch"] + ".patch"
                if gym
                else "/data/patches/" + r["id"] + ".patch"
            ),
            "Local patch ↗",
        )
    related = anchor(r["related_pr"], "Related discussion ↗") + anchor(
        r.get("project_pr"), "Project fix ↗"
    )
    method = {"generated": "Generated fix", "manual": "Individual fix"}.get(
        r["method"], ""
    )
    style = ' class="accent"' if status == "gap" else ""
    short = "Reasoning Gym" if gym else "Data Eng. Bench"
    term = " ".join(
        [
            r["id"],
            name,
            r["benchmark"],
            r["review"],
            str(r["operator"]),
            str(e.get("hub", {}).get("key", "")),
            str(e.get("hub", {}).get("model", "")),
        ]
    ).lower()
    return f'''<details class="result" id="{esc(r["name"])}" data-status="{status}" data-family="{esc(r["benchmark"])}" data-search="{esc(term)}">
<summary><small>{short}</small><strong>{esc(name)}</strong><span{style}>{esc(LABELS[status])}</span><span>{method}</span></summary>
<div class="body"><p>{esc(r["review"])}</p><div class="links">{anchor(r["instruction"], "Task ↗")}{anchor(r["source"], "Grader ↗")}{link}{related}</div>
{extra}</div></details>'''


def render(data, target):
    s = data["summary"]
    rows = data["tasks"]
    n = s["confirmed"]
    validated = s["patch_validated"]
    auto = s["by_method"].get("generated", 0)
    manual = s["by_method"].get("manual", 0)
    proposed = s["proposed"]
    pcount = len(s["pull_requests"])
    groups = defaultdict(list)
    for r in rows:
        if r["pr"]:
            groups[r["pr"]].append(r["name"].replace("_", " ").replace("-", " "))
    links = "".join(
        "<li>"
        + anchor(
            u,
            ("Reasoning Gym" if "reasoning-gym" in u else "Snowflake")
            + " #"
            + u.split("/")[-1],
        )
        + " · "
        + esc(", ".join(sorted(names)))
        + "</li>"
        for u, names in sorted(groups.items())
    )

    def piece(k, title, text):
        return f'<article><div class="cap">{k}</div><h3>{title}</h3><p>{text}</p></article>'

    proof = piece(
        "01 / Detection",
        f"{n} confirmed gaps",
        f"We tested 65 data engineering graders and 35 reasoning graders. Original answers earned full credit on {s['reference_pass']}. We reviewed every flag.",
    )
    proof += piece(
        "02 / Repair",
        f"{auto} generated fixes",
        f"Scripts drafted {auto} of {validated} fixes for repeated keys and extra words. We wrote {manual} individually. Each fix preserved full credit on the reference.",
    )
    proof += piece(
        "03 / Review",
        f"{pcount} scoring pull requests",
        f"We submitted changes covering {proposed} graders. Two local patches overlap with existing work, so we left them out of the submissions.",
    )
    patches = f"""<p>We verified {validated} repairs on the pinned upstream code. Each preserved full credit for the reference and reduced the score of at least one incorrect result.</p><ul>{links}</ul>
<p>Other contributors were already editing the Game of Life and GSM Symbolic scorers. We included the {anchor(CODE.replace("/tree/", "/blob/") + "/reasoning/grid.patch", "grid")} and {anchor(CODE.replace("/tree/", "/blob/") + "/reasoning/gsm.patch", "signed number")} patches in the study to avoid competing submissions. The time fix corrects new examples. Existing exports still need regeneration.</p>"""
    for url in s["project_pull_requests"]:
        patches += f"""<p>A separate {anchor(url, "project directory fix")} makes the price elasticity grader run the requested standalone project on DuckDB. We excluded it from the scoring repair totals.</p>"""
    method = f"""<p>We picked two projects that had merged outside grading fixes, including {anchor("https://github.com/open-thought/reasoning-gym/pull/609", "Reasoning Gym #609")} and {anchor("https://github.com/Snowflake-Labs/data-eng-bench/pull/17", "Snowflake #17")}. None of the earlier 210 task IDs were reused.</p>
<h3>Change the output</h3><p>For the database tasks, we ran each published solution on DuckDB and read the score from the task’s test script. We changed a column in a dbt model or added a duplicate row, then checked the resulting table. We excluded failed controls from the direct comparison.</p>
<p>For reasoning tasks, we selected 35 different scoring functions. We changed answers according to their format, ran each Harbor Python verifier and repeated the same inputs on the current source. The 424 attempts per version include original answers and whitespace controls.</p>
<h3>From alerts to fixes</h3>
<p>The original tasks yielded {s["paired"]} usable comparisons. {s["direct_flags"]} graders raised flags with passing controls, of which {s["direct_confirmed"]} showed a current grading gap. We reran two failed references with newer solutions. That uncovered two additional gaps in order intervals and inventory turnover. See each record for the individual runs.</p>
<p>We built the repair rules after observing repeated patterns in this sample. The counts show what could be automated here. They do not predict how often the rules will work on a new benchmark.</p>
<h3>Review the evidence</h3><p>Full credit for a changed answer is a reason to inspect it. A reordered list can be correct. A customer table with repeated IDs breaks an explicit rule. We checked the instructions and the intended behavior of each test before proposing fixes.</p>
<p>This selected sample measures the tested behaviors only. We ran no agents, estimated no model scores and used no live Snowflake warehouse. {anchor(CODE, "Read the methodology and limitations")}.</p>"""
    values = {
        "GAPS": n,
        "CODE": CODE,
        "PROOF": proof,
        "PATCHES": patches,
        "METHOD": method,
        "FILTERS": "".join(
            f'<option value="{k}">{v} ({s["statuses"][k]})</option>'
            for k, v in LABELS.items()
            if k in s["statuses"]
        ),
        "IDS": "".join(
            f'<div class="paperline{" changed" if i > 1 else ""}"><b>C-{i:04}</b><span>→</span><b>C-0001</b></div>'
            for i in range(1, 6)
        ),
        "RECORDS": "\n".join(
            record(r)
            for r in sorted(
                rows,
                key=lambda r: (
                    list(LABELS).index(r["status"]) if r["status"] != "no_flag" else 99,
                    r["benchmark"],
                    r["name"],
                ),
            )
        ),
    }
    html = (ROOT / "page.html").read_text()
    for key, value in values.items():
        html = html.replace("@@" + key + "@@", str(value))
    assert "@@" not in html
    (target / "index.html").write_text(html)


if __name__ == "__main__":
    data = assemble()
    write(data, OUT)
    render(data, OUT)
