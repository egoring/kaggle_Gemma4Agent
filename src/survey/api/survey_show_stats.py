#!/usr/bin/env python3
import json, glob, os
D = os.path.join(os.path.dirname(__file__), '..', 'results', 'external_survey')
for f in sorted(glob.glob(D + '/*.statistics.json')):
    j = json.load(open(f))
    if j['http'] != 200:
        continue
    for c in j['resp']['statistics']:
        if c['column_name'] in ('messages', 'trajectory') and c['column_type'] == 'list':
            print(os.path.basename(f), json.dumps(c['column_statistics']), 'partial=', j['resp'].get('partial'), 'num_examples=', j['resp'].get('num_examples'))
        if c['column_name'] in ('license_name', 'license', 'repo', 'resolved', 'target', 'reward') :
            print('   ', os.path.basename(f), c['column_name'], c['column_type'], json.dumps(c['column_statistics'])[:400])
