#!/usr/bin/env python3
"""Self-check: planned bytes == actual bytes on one small file (nebius/SWE-rebench filtered, ~34 MB file)."""
import json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import range_reader as rr

ds = 'nebius/SWE-rebench'; path = 'data/filtered-00000-of-00001.parquet'
b = rr.Budget('selfcheck')
t, info = rr.plan_file(rr.hf_url(ds, path), path, ['instance_id', 'repo'], b)
print(json.dumps(info, indent=1))
expected = info['planned_total_bytes']
print('expected (tail + planned chunks) =', expected, ' actual body bytes =', info['actual_bytes'], ' MATCH' if expected == info['actual_bytes'] else ' DIFF')
print('rows', len(t['instance_id']), 'httpx', sum(1 for r in t['repo'] if r == 'encode/httpx'))
