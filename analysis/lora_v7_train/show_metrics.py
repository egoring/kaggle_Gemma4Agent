#!/usr/bin/env python3
"""LoRA v7 TPU 학습 metrics.json 요약 출력 (읽기 전용). 사용: python3 show_metrics.py <train_out 폴더>"""
import json
import sys

d = sys.argv[1].rstrip('/') + '/'
print(open(d + 'launcher.json').read())
m = json.load(open(d + 'metrics.json'))
print(list(m.keys()))
for k in ['done', 'errors', 'stopped_by_guard', 'plan', 'data', 'summary', 'horizon_updates']:
    v = m.get(k)
    s = json.dumps(v, ensure_ascii=False)
    print(k, s[:1800])
    print()
print('checkpoints', json.dumps(m.get('checkpoints'), ensure_ascii=False)[:4000])
