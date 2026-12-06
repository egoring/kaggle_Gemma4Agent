"""records.jsonl 의 실행 순서(과제 k·번들·회전 위치)를 표로 찍는다. 사용: python3 tests/compare/show_order.py <records.jsonl>"""
import json
import sys

for ln in open(sys.argv[1], encoding="utf-8"):
    r = json.loads(ln)
    print(r["order_index"], r["pair_index"], r["instance_id"], r["bundle"], r["rot_pos"], r["status"])
