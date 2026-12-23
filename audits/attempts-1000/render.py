"""Render static evidence, map and summary. The trial browser uses results.json."""
from pathlib import Path
from html import escape
import json
import argparse
from report import OUT, HERE, build

def table_row(cells):
    return '<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in cells)+'</tr>'

def page():
    files=build()
    dataset=json.loads(files['results.json'])
    trials={r['trial']:r for r in dataset['rows']}
    rows=''
    for p in json.loads(files['monthly.json'])['attempts']:
        uid=p['trial']
        counted=trials[uid]['review']=='wrong-rejection'
        link=f'<a href="#trial-{uid}"><code>{uid[:8]}</code></a>'
        rows+=f'<tr><td>{link}</td><td>{p["original"]["passed"]}/95</td><td class="after">{p["patched"]["passed"]}/95</td><td>{"Yes" if counted else "No"}</td></tr>'
    cohort=''.join(table_row((v['name'],v['tasks'],v['attempts'],v['passes'],v['flags'],v['wrong_rejections'])) for v in dataset['summary']['by_benchmark'].values())
    squares=[]
    for r in trials.values():
        css='flag' if r['flags'] else ''
        if r['review']=='wrong-rejection':
            css='error' if r['flags'] else 'outside'
        squares.append('<b class="'+css+'"></b>' if css else '<b></b>')
    template=(HERE/'page.html').read_text()
    return template.replace('BENCHROWS',cohort).replace('id="pairBody">','id="pairBody">'+rows).replace('Ordered by frozen roster.">','Ordered by frozen roster.">'+''.join(squares))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    html=page()
    target=OUT/'index.html'
    if args.write:
        target.write_text(html)
    if target.read_text()!=html:
        raise SystemExit('Page differs from results')
