"""budget_pick.py : compare_budget 커널의 과제 선택 규칙 (kanban t_1c231bd1, 설계 t_d52951f4). 파일을 읽기만 한다.

규칙: v10_temp10 실행 기록(abv2, compare_v20·v22·v23)에서 budget_hit 이 tool 또는 time 이었던 과제 중
      data/valset/valset_v4.txt 에 있고 configs/valset_v4_envs.json 에 환경이 있는 것 = 후보.
      예산 과제 6개 = random.Random(1104).sample(sorted(후보), 6)  (정렬 목록에서 비복원 추출, 결과 순서 그대로).
      대조 2개 = rich_3905, rich_3006.  과제 순서: 예산 6개를 뽑힌 순서대로 앞에 두고 대조 2개를 자리 1·4 에 끼운다 (아래 order()).
사용: python3 src/budget_pick.py   (후보·선택·순서를 출력)
"""
import json
import os
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "v10_temp10"
SEED, N_BUDGET = 1104, 6
CONTROLS = ["rich_3905", "rich_3006"]
# v10 실행 기록 원본. abv2 는 reviewer-bot 캐시 안(analysis/editfail_classify.py 와 같은 경로), 나머지는 저장소 data/.
ABV2_RECORDS = Path(os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/records.jsonl"))
SOURCES = [("abv2", ABV2_RECORDS)] + [(v, ROOT / "data" / f"compare_{v}_gpu" / "compare" / "records.jsonl") for v in ("v20", "v22", "v23")]


def v10_budget_hits():
    """-> {instance_id: [(출처, budget_hit), ...]}  (v10_temp10 번들 기록 중 budget_hit 이 tool·time 인 것만)"""
    out = {}
    for name, p in SOURCES:
        for ln in open(p, encoding="utf-8"):
            ln = ln.strip()
            if not ln:
                continue
            r = json.loads(ln)
            if r.get("bundle") == BASE and r.get("budget_hit") in ("tool", "time"):
                out.setdefault(r["instance_id"], []).append((name, r["budget_hit"]))
    return out


def candidates():
    v4 = set((ROOT / "data" / "valset" / "valset_v4.txt").read_text().split())
    envs = json.loads((ROOT / "configs" / "valset_v4_envs.json").read_text())["tasks"]
    hits = v10_budget_hits()
    return sorted(i for i in hits if i in v4 and i in envs), hits


def pick():
    cand, hits = candidates()
    budget = random.Random(SEED).sample(cand, N_BUDGET)
    return budget, cand, hits


def order(budget=None):
    """과제 순서 8개: 대조 2개를 자리 1·4 에 둔다(compare_v20·v22·v23 의 자리 1·4·7 대조 배치와 같은 방식, 대조가 2개라 1·4)."""
    budget = list(budget or pick()[0])
    b = iter(budget)
    return [CONTROLS[0] if k == 1 else CONTROLS[1] if k == 4 else next(b) for k in range(8)]


if __name__ == "__main__":
    budget, cand, hits = pick()
    print(f"후보 {len(cand)}개:", cand)
    print("V4 밖 또는 환경 없음으로 제외:", sorted(set(hits) - set(cand)))
    print(f"예산 과제 {len(budget)}개 (Random({SEED}).sample):", budget)
    print("겹침(후보 안에 대조 과제):", [c for c in CONTROLS if c in cand])
    print("과제 순서(8):", order(budget))
