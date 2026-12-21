"""Render the study as static HTML with optional client-side filtering."""
from html import escape as esc
from pathlib import Path
import argparse
import json

ROOT = Path(__file__).resolve().parent
GIT = "https://github.com/raulkr/reward-order"
PATCH = GIT + "/blob/v0.7.0/audits/harbor-repairs/data/patches/"
PR = "https://github.com/Snowflake-Labs/data-eng-bench/pull/"
LABELS = {"jitto-build": "Jitto Build", "data-agent": "data-agent"}
OUT = {"pass": "Kept pass", "fail": "Kept fail", "execution_error": "Test error",
       "lost": "Lost credit", "gained": "Gained credit", "baseline_mismatch": "Unmatched"}
METHODS = {"file_calls": "Recorded file operations", "literal_writes": "Literal writes and edits",
           "isolated_edits": "Isolated file edits"}
TASKS = {
    "dbt-calculate-running-balance": ("Running balance", "Check that both account reports cover the same customers."),
    "dbt-customer-acquisition-channel-performance": ("Customer acquisition", "Reject duplicate acquisition channels."),
    "dbt-customer-cltv-forecasting": ("Lifetime value forecast", "Check for repeated customer IDs."),
    "dbt-customer-risk-scoring": ("Customer risk", "Require one row per customer ID."),
    "dbt-fix-paid-search-attribution": ("Paid search attribution", "Compare row counts before comparing sets of report rows."),
    "dbt-hr-analytics": ("HR analytics", "Check employee IDs for duplicates."),
    "dbt-inventory-stockout-risk": ("Stockout risk", "Check the number of warehouse and product variant pairs against the source."),
    "dbt-inventory-turnover-analysis": ("Inventory turnover", "Check that each SKU and warehouse pair occurs only once."),
    "dbt-multi-warehouse-stock-rebalance": ("Warehouse rebalancing", "Require a distinct, non-null variant ID on each row."),
    "dbt-order-interval-metrics": ("Order intervals", "Check that the customer ID is unique across rows."),
    "dbt-product-return-analysis": ("Product returns", "Require a distinct, non-null product ID on each row."),
    "dbt-product-sales-velocity": ("Sales velocity", "Check for repeated product IDs."),
    "dbt-warehouse-fulfillment-analytics": ("Warehouse fulfillment", "Require a distinct, non-null warehouse ID on each row."),
    "workforce-analytics": ("Workforce analytics", "Check for unique, non-null employee keys."),
}


def status(r):
    return str(r["reward"]) if r["reward"] in (0, 1) else "–"


def counts(r):
    return ", ".join(f"{r[k]} {k}" for k in ("passed", "failed", "errors", "skipped")
                     if r[k]) or "No results"


def marks(rows):
    output = []
    for agent, name in LABELS.items():
        items = sorted([r for r in rows if r["agent"] == agent], key=lambda r: (r["task"], r["trial"]))
        links = []
        for i, r in enumerate(items):
            label = f'{name} · {TASKS[r["task"]][0]} · {r["trial"][:8]} · {OUT[r["outcome"]]}'
            links.append(f'<a class="mark {r["outcome"]}" style="--i:{i}" href="#t-{r["trial"]}" '
                         f'title="{esc(label)}" aria-label="{esc(label)}"></a>')
        output.append(f'<div class="band"><b>{name}</b><div class="grid">{"".join(links)}</div></div>')
    return "".join(output)


def entry(r):
    code = r["outcome"]
    a, b = r["original"], r["patched"]
    task, uid = r["task"], r["trial"]
    name, rule = TASKS[task]
    pairs = []
    for title, arm in (("Archived", r["archived"]), ("Original", a), ("Patched", b)):
        pairs.append(f'<tr><th>{title}</th><td>{status(arm)}</td><td>{counts(arm)}</td></tr>')
    tests = sorted(set(a["failed_ids"] + a["error_ids"] + b["failed_ids"] + b["error_ids"]))
    test_note = f'<p>Failed or errored checks · <code>{esc(", ".join(tests))}</code></p>' if tests else ""
    if code == "execution_error":
        test_note += '<p><strong>Excluded from the comparison.</strong> Restoring the recorded dbt profile setting in a <a href="profile.json">separate run</a> reproduced the five setup errors. The patched grader also stopped at setup.</p>'
    if code == "baseline_mismatch":
        test_note += '<p><strong>Excluded.</strong> The baseline could not reproduce all historical results.</p>'
    return f"""
<details id="t-{uid}" data-task="{task}" data-agent="{r['agent']}" data-outcome="{code}">
<summary><span>{name}</span><span>{LABELS[r['agent']]}</span><code>{uid[:8]}</code>
<span class="pair">{status(a)} → {status(b)}</span><span class="verdict {code}">{OUT[code]}</span></summary>
<div class="record"><div><strong>What changed in the grader?</strong><p>{rule}</p>
<p>{METHODS[r['method']]} · {r['files']} recovered files</p>
<a href="{PATCH}{task}.patch">Scoring diff ↗</a> &nbsp; <a href="{r['source']}">Source job ↗</a>
</div><div><table><thead><tr><th>Run</th><th>Score</th><th>Test outcomes</th></tr></thead>
<tbody>{''.join(pairs)}</tbody></table>{test_note}<p class="id">Trial <code>{uid}</code></p>
<a href="#t-{uid}">Link to this attempt</a></div></div></details>"""


def render(dest):
    data = json.loads((dest / "results.json").read_text())
    summary = data["summary"]
    rows = data["trials"]
    local = data.get("local_crosscheck", [])
    options = "".join(f'<option value="{key}">{label[0]}</option>' for key, label in TASKS.items())
    verbs = "".join(f'<option value="{key}">{label}</option>' for key, label in OUT.items()
                    if any(r["outcome"] == key for r in rows))
    totals = []
    for agent, label in LABELS.items():
        a = data["agents"][agent]
        pr = 10 if agent == "jitto-build" else 20
        totals.append(f'<tr><th><a href="{PR}{pr}">{a["label"]}</a></th>'
                      f'<td>{a["archived_passes"]}/{a["selected"]}</td>'
                      f'<td>{a["original_passes"]}/{a["comparable"]}</td>'
                      f'<td>{a["patched_passes"]}/{a["comparable"]}</td><td>{a["changed"]}</td></tr>')
    values = dict(summary, **{
        "marks": marks(rows), "totals": "".join(totals), "tasks": options, "outcomes": verbs,
        "records": "".join(entry(r) for r in rows), "controls": data["controls"]["passed"],
        "protocol": data["protocol"], "patches": data["patches"],
        "workflow": data["workflow"], "analysis": data["analysis"], "local": len(local),
    })
    template = (ROOT / "page.html").read_text()
    for key, value in values.items():
        template = template.replace("{{" + key + "}}", str(value))
    if "{{" in template:
        raise ValueError("Unresolved field")
    (dest / "index.html").write_text(template)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dest", type=Path)
    render(parser.parse_args().dest)
