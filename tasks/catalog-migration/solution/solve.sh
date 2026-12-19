#!/bin/sh
set -eu
python3 - <<'PY'
import csv, json
def snapshot(filename, delimiter):
    result = {}
    with open(filename, encoding='utf-8-sig', newline='') as stream:
        for row in csv.DictReader(stream, delimiter=delimiter):
            flags = row["native_commerce(checkout_eligibility:cart_eligibility)"] or "FALSE:TRUE"
            result[row['id']] = (*flags.split(':'), row['merchant_item_id'].strip() or row['id'])
    return result
a = snapshot('/app/before.tsv','\t')
b = snapshot('/app/after.csv',',')
out = {i: ['removed'] for i in a.keys() - b.keys()}
out.update({i: ['added'] for i in b.keys() - a.keys()})
for i in a.keys() & b.keys():
    changes = [label + ('_on' if b[i][j]=='TRUE' else '_off')
               for j,label in enumerate(['checkout','cart']) if a[i][j]!=b[i][j]]
    if a[i][2]!=b[i][2]:
        changes.append('id_changed')
    if changes:
        out[i] = changes
with open('/app/output/report.json','w') as f:
    json.dump(out, f, sort_keys=True)
PY
