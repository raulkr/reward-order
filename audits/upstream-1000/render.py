"""Render the study with static totals and links, plus a progressively enhanced trial browser."""
from html import escape
import json
from pathlib import Path
import re
HERE=Path(__file__).resolve().parent
SNOW_RUN='51280764313'
REASONS={'no-saved-output':'No saved output','connection-only':'Connection settings only',
         'unchanged':'Unchanged grader','judge-required':'New judgment needed',
         'replay-error':'Replay error','baseline-mismatch':'Baseline mismatch'}
SHORT={'dbt-cart-abandonment-recovery':'Cart recovery','dbt-supplier-scorecard':'Supplier scorecard',
       'fifo-inventory-cogs':'FIFO inventory','fin-saccr-rwa':'SA-CCR risk weights','intrastat-meldung':'Intrastat filing',
       'satb-audio-transcription':'SATB transcription','photonic-waveguide-routing':'Waveguide routing'}


def render(data):
    s=data['summary']
    trial=data['rows']
    tasks=sorted(data['replayed_tasks'],key=lambda t:(-t['changed'],t['task']))
    assert {r['task'] for r in trial if r['delta']}=={'music-harmony','dbt-cart-abandonment-recovery'}
    assert (s['gained'],s['lost'])==(12,0)
    assert s['exclusions']=={'unchanged':144,'connection-only':216,'judge-required':2,'no-saved-output':5}
    assert all(r['status']=='paired' or r['delta'] is None for r in trial)
    assert len(tasks)==13
    tasktable=''
    for t in tasks:
        task=t['task']
        label=SHORT.get(task,task.replace('-',' ').capitalize())
        highlight=' class="after"' if t['changed'] else ''
        tasktable+=f'<tr><td><a href="#task-{task}">{escape(label)}</a></td><td>{t["paired"]}</td><td>{t["old_passes"]}</td><td{highlight}>{t["new_passes"]}</td></tr>\n'
    table=options=filters=''
    for b in data['benchmarks']:
        label=escape(b['label'])
        link='https://github.com/'+b['repository']+'/tree/'+b['revision']+'/tasks'
        n=b['changed'] if b['paired'] else '–'
        table+=f'<tr><td><a href="{link}">{label}</a></td><td>{b["tasks"]}</td><td>{b["attempts"]}</td><td>{b["eligible"]}</td><td>{b["paired"]}</td><td>{n}</td></tr>\n'
        options+=f'<option value="{b["benchmark"]}">{label}</option>'
    for reason in s['exclusions']:
        filters+=f'<option value="{reason}">{REASONS[reason]}</option>'
    prior=(HERE.parent/'attempts-1000/page.html').read_text()
    css=prior.split('<style>')[1].split('</style>')[0]
    brand=prior[prior.index('<body><header>'):prior.index('<nav>')].strip()
    excluded=len(trial)-s['paired']
    params=dict(css=css,brand=brand,method=data['method'],action='https://github.com/raulkr/reward-order/tree/v0.9.0/integration/upstream',
                filters=filters,options=options,benchmarks=table,tasktable=tasktable,snowrun=SNOW_RUN,
                excluded=excluded,rate=f"{100*s['changed']/s['paired']:.2f}",
                reasons=json.dumps(REASONS),direction='All 12 changes went from fail to pass.',
                finding='Two tasks accounted for all 12 changes. The other 11 replayed tasks kept every comparable score.',
                gaps='Of 638 attempts sent to replay, five lacked saved work. Two were production plans, two were waveguide routes and one was a harmonization.',
                map='<b class="flip"></b>'*s['changed']+'<b class="paired"></b>'*s['stable']+'<b></b>'*excluded,**s)
    text=(HERE/'page.html').read_text()
    return re.sub(r'@@([a-z_]+)@@',lambda m:str(params[m[1]]),text)
