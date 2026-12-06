"""analysis/ctx_abv2_ref.py : (1) v22 비교 CORE 8 선택 규칙 재현, (2) abv2 v10_temp10 34 trace 의 기전 지표 ①~④ 참고값 (kanban t_216ff420).

선택 규칙(설계 t_d0d8065b): abv2 의 두 번들(v9_budgetfit, v10_temp10) 68 trace 에서 압축(ctx_summary 정의: 직전 프롬프트 >= 14,000 이고 다음 < 0.7배)을 센다.
한 과제가 두 번들 중 어느 한쪽에서든 압축 >= 2회이면 후보. 대조 3(rich_3905·3006·3718)을 빼고 V4 안인 과제를 정렬한 목록 12개에서
random.Random(1102).sample(목록, 8) 이 CORE 8 과 같은지 확인한다. (후보를 '합계 >= 2' 나 'v10 만'으로 세면 12개가 안 나온다 — 탐색 결과는 작업 기록.)
사용: python3 analysis/ctx_abv2_ref.py [--json out.json]
"""
import collections
import glob
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ctx_summary as X  # noqa: E402
import malformed_args as MA  # noqa: E402

ROOT = os.path.dirname(HERE)
ABV2 = os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2")
EXPECT_CANDIDATES = "fastapi_15661 rich_3105 rich_3454 rich_3480 rich_3772 rich_3777 rich_3882 rich_3930 rich_3934 rich_3942 rich_3944 rich_4077".split()
EXPECT_CORE = ["rich_3105", "rich_3454", "rich_3480", "rich_3777", "rich_3882", "rich_3934", "rich_3944", "rich_4077"]
CONTROLS = {"rich_3905", "rich_3006", "rich_3718"}
SEED, N_CORE = 1102, 8


def abv2_metrics(root=ABV2):
    """{번들: {과제: trace_metrics}}"""
    out = {}
    for d in sorted(glob.glob(os.path.join(root, "*", "traces"))):
        out[os.path.basename(os.path.dirname(d))] = X.folder_trace_metrics(d)
    return out


def select(metrics, v4):
    per = collections.defaultdict(dict)
    for b, tm in metrics.items():
        for t, m in tm.items():
            per[t][b] = m["compressions"]
    cand = sorted(t for t, d in per.items() if max(d.values()) >= 2 and t not in CONTROLS and t in v4)
    return cand, random.Random(SEED).sample(cand, N_CORE)


def main(argv):
    v4 = set(open(os.path.join(ROOT, "data/valset/valset_v4.txt")).read().split())
    met = abv2_metrics()
    runs = sum(len(t) for t in met.values())
    comps = sum(m["compressions"] for t in met.values() for m in t.values())
    runs_c = sum(m["compressions"] > 0 for t in met.values() for m in t.values())
    print(f"abv2 trace {runs}개 ({', '.join(f'{b}={len(t)}' for b, t in met.items())}), 압축 {comps}회, 압축 있는 실행 {runs_c}")
    cand, core = select(met, v4)
    print(f"후보 {len(cand)}개: {cand}")
    print(f"후보 == 설계의 12개: {'YES' if cand == EXPECT_CANDIDATES else 'NO'}")
    print(f"random.Random({SEED}).sample(후보, {N_CORE}) = {core}")
    print(f"CORE 8 과 일치(집합 비교; sample 은 순서가 섞여 나온다, 커널 순서는 정렬 CORE): {'YES' if sorted(core) == EXPECT_CORE else 'NO'}")
    # 참고값: v10_temp10 34 trace (대상 과제 전체)
    v10 = met["v10_temp10"]
    mal = MA.count(os.path.join(ABV2, "v10_temp10"))
    reads = sum(m["reads"] for m in v10.values())
    ranged = sum(m["ranged"] for m in v10.values())
    chars = [m["read_chars"] for m in v10.values()]
    ref = {
        "n_traces": len(v10), "reads": reads, "ranged": ranged, "ranged_ratio": ranged / reads if reads else None,
        "read_chars_total": sum(chars), "read_chars_mean": sum(chars) / len(chars), "read_chars_median": sorted(chars)[len(chars) // 2],
        "rereads": sum(m["rereads"] for m in v10.values()), "compressions": sum(m["compressions"] for m in v10.values()),
        "runs_with_compression": sum(m["compressions"] > 0 for m in v10.values()), "broken_calls": mal["total"], "broken_by_tool": mal["by_tool"],
    }
    print("\nabv2 v10_temp10 참고값 (판정 아님):")
    for k, v in ref.items():
        print(f"  {k}: {round(v, 4) if isinstance(v, float) else v}")
    if "--json" in argv:
        json.dump({"candidates": cand, "core": core, "ref": ref}, open(argv[argv.index("--json") + 1], "w"), ensure_ascii=False, indent=1)
    return 0 if (cand == EXPECT_CANDIDATES and sorted(core) == EXPECT_CORE) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
