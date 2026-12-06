"""v4full_pick.py : v4full_v10 커널의 과제 순서 (kanban t_4236d96f). 파일을 읽기만 한다.

과제 = data/valset/valset_v4.txt 108개 전부. 순서 = 고정 시드로 저장소별로 섞은 뒤, 저장소를 번갈아 배치한다.
번갈아 배치 규칙(결정적): i번째 자리마다 '목표 비율 x (i+1) - 이미 놓은 수'가 가장 큰 저장소의 다음 과제를 놓는다(동점이면 큰 저장소 먼저).
  -> fastapi 60 : rich 45 : requests 2 : httpx 1 이 고르게 퍼진다(같은 저장소 연속 최대 2개). 저장소 덩어리가 시간 편향을 만들지 않게 하려는 것.
사용: python3 src/v4full_pick.py   (순서를 출력)
"""
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = 20261104


def repo_of(iid):
    return iid.rsplit("_", 1)[0]


def order(task_ids=None, seed=SEED):
    ids = sorted(task_ids if task_ids is not None else (ROOT / "data" / "valset" / "valset_v4.txt").read_text().split())
    by = {}
    for t in ids:
        by.setdefault(repo_of(t), []).append(t)
    rng = random.Random(seed)
    for r in sorted(by):   # 저장소 이름 정렬 순서로 섞어 같은 입력이면 항상 같다
        rng.shuffle(by[r])
    n = len(ids)
    placed = {r: 0 for r in by}
    out = []
    for i in range(n):
        # 부족분(목표 - 놓은 수)이 가장 큰 저장소, 동점이면 큰 저장소 -> 이름
        r = max((r for r in by if placed[r] < len(by[r])), key=lambda r: (len(by[r]) * (i + 1) / n - placed[r], len(by[r]), r))
        out.append(by[r][placed[r]])
        placed[r] += 1
    assert sorted(out) == ids
    return out


if __name__ == "__main__":
    o = order()
    print(len(o))
    for k, t in enumerate(o):
        print(k, t)
