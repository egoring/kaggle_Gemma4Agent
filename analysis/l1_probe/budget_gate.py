"""관문 (kanban t_bddacadc 리뷰 r1 🔴1): ref_trace 의 '예산에 집계된 호출' 합계(부모 + reviewer 내부)가 하네스 카운터 task_results.tool_calls 와 같은가.
대상: data/compare*_gpu 실제 GPU trace 전부 + results/v28_p7_local P7 trace. 사용: python3 analysis/l1_probe/budget_gate.py  (불일치가 있으면 종료코드 1)"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import reviewtool_summary as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))


def check(pattern):
    n = ok = 0
    bad = []
    for tr in sorted(glob.glob(os.path.join(ROOT, pattern))):
        d = os.path.dirname(tr)
        for line in open(tr, encoding="utf-8"):
            r = json.loads(line)
            p = os.path.join(d, "traces", f"trace_{r['instance_id']}.json")
            if not os.path.exists(p):
                continue
            got, want = R.ref_trace(p)["counted_total"], r.get("tool_calls")
            n += 1
            ok += got == want
            if got != want:
                bad.append((os.path.relpath(d, ROOT), r["instance_id"], want, got))
    return n, ok, bad


def main():
    fails = 0
    for label, pat in (("GPU trace", "data/compare*_gpu/compare/*/task_results.jsonl"), ("P7 로컬 e4b", "results/v28_p7_local/compare/*/task_results.jsonl")):
        n, ok, bad = check(pat)
        print(f"{label}: 집계 합계 == task_results.tool_calls  {ok}/{n}")
        for b in bad[:10]:
            print("  불일치 (폴더, 과제, 하네스, 센 값):", b)
        fails += n - ok
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
