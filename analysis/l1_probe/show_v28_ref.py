"""v28 가짜 모델 로그(.atif.json = 하네스가 trace_<id>.json 으로 저장하는 ATIF)와 P7 e4b 실행 trace 에서 참고 지표 R1~R3 을 계산해 보인다 (kanban t_bddacadc).
사용: python3 analysis/l1_probe/show_v28_ref.py"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import reviewtool_summary as R  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))


def show(label, path):
    r = R.ref_trace(path)
    print(f"{label:48s} R1 시도={r['attempts']} 턴={r['turns_to_reviewer']} | R2 남은예산={r['r2']} | R3 내부호출 집계={r['internal_counted']}/전체={r['internal_all']} 편집={r['internal_edits']} 제출={r['submitted']}")
    return r


def main():
    print("== 가짜 모델 로그 (run1/run2)")
    for p in sorted(glob.glob(os.path.join(HERE, "logs", "v28_*.atif.json"))):
        show(os.path.basename(p).replace(".json.atif.json", ""), p)
    print("== P7 로컬 e4b (v28_reviewtool)")
    for p in sorted(glob.glob(os.path.join(ROOT, "results", "v28_p7_local", "compare", "v28_reviewtool", "traces", "trace_*.json"))):
        show(os.path.basename(p), p)
    print("== P7 로컬 e4b (v10_temp10, reviewer 없음)")
    for p in sorted(glob.glob(os.path.join(ROOT, "results", "v28_p7_local", "compare", "v10_temp10", "traces", "trace_*.json"))):
        show(os.path.basename(p), p)


if __name__ == "__main__":
    main()
