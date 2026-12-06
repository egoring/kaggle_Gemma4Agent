"""LoRA v5 GPU 점검(t_80d29f36) 실패 분류표 (AGENTS §4). 판정에는 쓰지 않는 보고용.
입력: results/lora_v5_verify/raw/harness_records.jsonl + harness/<arm>/test_outputs/<id>.log
분류: src/abv2/abv2_lib.py classify_failure (프로젝트 5분류) 그대로.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src", "abv2"))
from abv2_lib import classify_failure  # noqa: E402

RAW = os.path.join(ROOT, "results", "lora_v5_verify", "raw")
CLASSES = ("빈 패치", "패치 적용 실패", "테스트 실패", "시간·예산 초과", "도구 루프·형식 오류")


def main():
    recs = [json.loads(l) for l in open(os.path.join(RAW, "harness_records.jsonl")) if l.strip()]
    by = {"base": [], "lora": []}
    for r in recs:
        by[r["bundle"]].append(r)
    counts = {a: {c: 0 for c in CLASSES} for a in by}
    print("arm | task | resolved | class | budget_hit | patch_chars | tools | agent_s | error | log")
    for arm in ("base", "lora"):
        for r in by[arm]:
            tp = os.path.join(RAW, "harness", arm, "test_outputs", r["instance_id"] + ".log")
            out = open(tp, errors="replace").read() if os.path.exists(tp) else ""
            c = classify_failure(r, out)
            if c:
                counts[arm][c] += 1
            print(f"{arm} | {r['instance_id']} | {int(bool(r['resolved']))} | {c} | {r.get('budget_hit')} | "
                  f"{r.get('agent_patch_chars')} | {r.get('tool_calls')} | {r.get('agent_wall_s')} | "
                  f"{r.get('error')} | harness/{arm}/logs/{r['instance_id']}.log")
    print()
    print("class counts (unresolved only)      base  lora")
    for c in CLASSES:
        print(f"  {c:<14} {counts['base'][c]:>10} {counts['lora'][c]:>5}")
    for arm in by:
        print(arm, "resolved", sum(1 for r in by[arm] if r["resolved"]), "/", len(by[arm]),
              "unresolved", sum(counts[arm].values()))


if __name__ == "__main__":
    main()
