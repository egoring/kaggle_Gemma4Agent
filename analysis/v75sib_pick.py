"""v75sib 과제 5개 선택(카드 t_d520dce4 규칙, 결과를 보기 전에 고정).
규칙: results/sibling_check/runs.json 의 W 실행 중 0 < cov < 1 이면서 형제 위치를 놓친 실행(n_sibling_missed > 0) 수가 많은 순, 동률은 id 순. fastapi_14851 제외. 상위 5과제.
(대조 rich_3718 은 5과제에 넣지 않는다.) 출력은 id·개수만."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
runs = json.loads((ROOT / "results/sibling_check/runs.json").read_text())
cnt, nruns = Counter(), Counter()
for r in runs:
    if r.get("group") != "W" or r["iid"] in ("fastapi_14851", "rich_3718"):
        continue
    if 0 < r["cov"] < 1 and r.get("n_sibling_missed", 0) > 0:
        cnt[r["iid"]] += 1
    if 0 < r["cov"] < 1:
        nruns[r["iid"]] += 1
rank = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))
if __name__ == "__main__":
    print("후보(과제: 조건 만족 실행 수)")
    for k, v in rank:
        print(f"  {k}: {v}  (0<cov<1 실행 {nruns[k]})")
    print("선택 5:", [k for k, _ in rank[:5]])
