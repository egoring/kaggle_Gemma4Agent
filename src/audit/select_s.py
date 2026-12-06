"""audit_cause 의 대상 과제 집합 S 선택 (kanban t_9ad31838). 순수 로직 — 결과를 보기 전에 고정한 규칙.

과제 판정 = (empty resolved, gold resolved) 쌍. 'valid' = empty FAIL & gold PASS.
S = (Kaggle r1 판정 != controls_v1 판정) ∪ (Kaggle r1 판정 != controls_v3_r1 판정)   # 쌍 단위: valid 여부가 같아도 한 조건만 다르면 포함
    + 일치 대조: Kaggle r1, controls_v1, controls_v3_r1 판정이 모두 같고 valid 인 과제 중 fastapi 3 + rich 3
      (random.Random(0) 으로 정렬 목록에서 sample, 후보가 모자라면 있는 만큼).
"""
import json
import random
from pathlib import Path

CTRL_FASTAPI, CTRL_RICH = 3, 3
SEED = 0


def load_rows(path):
    out = {}
    p = Path(path)
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            try:
                r = json.loads(ln)
            except json.JSONDecodeError:
                continue
            out[r["instance_id"]] = r
    return out


def pair_map(base):
    """base/{empty,gold}.jsonl -> {id: (empty_resolved, gold_resolved)} (두 조건 다 있는 id 만)."""
    e, g = load_rows(Path(base) / "empty.jsonl"), load_rows(Path(base) / "gold.jsonl")
    return {i: (bool(e[i]["resolved"]), bool(g[i]["resolved"])) for i in e if i in g}


def is_valid(pair):
    return (not pair[0]) and pair[1]


def repo_of(i):
    return i.rsplit("_", 1)[0]


def select(kaggle_r1, v1, v3):
    """세 {id: (empty, gold)} 맵 -> dict."""
    ids = sorted(set(kaggle_r1) & set(v1) & set(v3))
    d1 = {i for i in ids if kaggle_r1[i] != v1[i]}
    d3 = {i for i in ids if kaggle_r1[i] != v3[i]}
    diff = sorted(d1 | d3)
    agree = [i for i in ids if kaggle_r1[i] == v1[i] == v3[i] and is_valid(kaggle_r1[i])]
    rng = random.Random(SEED)
    ctrl = []
    for repo, n in (("fastapi", CTRL_FASTAPI), ("rich", CTRL_RICH)):
        cand = [i for i in agree if repo_of(i) == repo]
        ctrl += rng.sample(cand, min(n, len(cand)))
    ctrl = sorted(ctrl)
    return {"S": sorted(set(diff) | set(ctrl)), "diff": diff, "diff_v1": sorted(d1), "diff_v3": sorted(d3), "controls": ctrl,
            "agree_pool": {r: sum(repo_of(i) == r for i in agree) for r in ("fastapi", "rich")},
            "kaggle_only_fastapi": sorted(i for i in ids if repo_of(i) == "fastapi" and is_valid(kaggle_r1[i]) and not is_valid(v1[i]))}


def main(root=None):
    root = Path(root) if root else Path(__file__).resolve().parents[2]
    return select(pair_map(root / "results/audit_sandbox/audit/r1"), pair_map(root / "results/controls_v1"), pair_map(root / "results/controls_v3_r1"))


if __name__ == "__main__":
    import collections
    import sys
    s = main()
    if len(sys.argv) > 1:   # 사용: select_s.py <out.json>  -> S·대조·H1 분모를 고정 파일로 남긴다
        Path(sys.argv[1]).write_text(json.dumps(s, indent=1), encoding="utf-8")
        Path(sys.argv[1]).with_suffix(".txt").write_text("\n".join(s["S"]) + "\n", encoding="utf-8")
    print("diff", len(s["diff"]), "diff_v1", len(s["diff_v1"]), "diff_v3", len(s["diff_v3"]), "controls", s["controls"], "pool", s["agree_pool"])
    print("|S| =", len(s["S"]), dict(collections.Counter(repo_of(i) for i in s["S"])))
    print("kaggle_only_fastapi", len(s["kaggle_only_fastapi"]))
    for i in ["requests_7309", "requests_7315", "requests_7427", "requests_6644", "rich_3468", "rich_4079", "fastapi_14077"]:
        print(i, i in s["S"])
