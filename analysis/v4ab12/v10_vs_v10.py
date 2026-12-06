#!/usr/bin/env python3
"""v10(11/26, results/v4full_v78) 대 v10(11/28, results/v4ab12) 날짜 간 잡음 — 판정 무관 참고 지표.

규칙(카드 t_ca25c156 5절, reviewer 사전 등록): V4 108과제 전부를 짝짓는다.
채점 행이 없는 과제(패치 파일 없음 = 채점하지 않음)와 harness_error 행은 미해결로 센다.
harness_error 행 수는 따로 적는다. 출력: results/v4ab12/v10_vs_v10_1126_1128.md
"""
import json, os, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P26 = os.path.join(ROOT, "results/v4full_v78/v4_grade_base.jsonl")
P28 = os.path.join(ROOT, "results/v4ab12/v4_grade_base.jsonl")
TASKS = os.path.join(ROOT, "data/valset/valset_v4.txt")
OUT = os.path.join(ROOT, "results/v4ab12/v10_vs_v10_1126_1128.md")


def load(p):
    rows = {}
    for ln in open(p):
        ln = ln.strip()
        if ln:
            r = json.loads(ln)
            rows[r["instance_id"]] = r
    return rows


def solved(rows, t):
    r = rows.get(t)
    return bool(r and r.get("resolved") is True and not r.get("harness_error"))


def repo(t):
    return t.rsplit("_", 1)[0]


def main():
    tasks = [x.strip() for x in open(TASKS) if x.strip()]
    assert len(tasks) == 108, len(tasks)
    a26, a28 = load(P26), load(P28)
    for nm, rows in (("11/26", a26), ("11/28", a28)):
        extra = set(rows) - set(tasks)
        assert not extra, (nm, extra)
    he26 = sum(1 for r in a26.values() if r.get("harness_error"))
    he28 = sum(1 for r in a28.values() if r.get("harness_error"))
    only26, only28, both, neither = [], [], [], []
    for t in tasks:
        s26, s28 = solved(a26, t), solved(a28, t)
        (both if s26 and s28 else only26 if s26 else only28 if s28 else neither).append(t)
    assert len(only26) + len(only28) + len(both) + len(neither) == 108
    repos = sorted({repo(t) for t in tasks})
    per = defaultdict(lambda: dict(n=0, s26=0, s28=0, a=0, b=0, both=0, neither=0))
    for t in tasks:
        d = per[repo(t)]; d["n"] += 1
        d["s26"] += solved(a26, t); d["s28"] += solved(a28, t)
    for lst, k in ((only26, "a"), (only28, "b"), (both, "both"), (neither, "neither")):
        for t in lst:
            per[repo(t)][k] += 1
    s26, s28 = len(only26) + len(both), len(only28) + len(both)
    L = []
    L.append("# v10 대 v10 — 11/26(results/v4full_v78) 대 11/28(results/v4ab12 base 팔), V4 108과제 [참고·판정 무관]\n")
    L.append("조건: 같은 번들 `v10_temp10.zip`(b217467b…), 같은 V4 108과제, 로컬 Docker 채점(grade_patches_v3). 날짜·호스트·커널이 다르다(11/26은 v4full_v78 커널, 11/28은 v4ab12 같은 커널 A/B의 base 팔).")
    L.append("집계 규칙(사전 등록): 채점 행이 없는 과제 = 패치 파일이 없어 채점하지 않은 과제 = 미해결. `harness_error` 행도 미해결로 센다.\n")
    L.append("| 항목 | 11/26 | 11/28 |\n|---|---|---|")
    L.append(f"| 채점 행 수 | {len(a26)} | {len(a28)} |")
    L.append(f"| 행 없음(미해결로 셈) | {108-len(a26)} | {108-len(a28)} |")
    L.append(f"| harness_error 행 | {he26} | {he28} |")
    L.append(f"| 해결 / 108 | {s26} | {s28} |\n")
    L.append("| 구분 | 과제 수 |\n|---|---|")
    L.append(f"| 11/26만 해결 (a) | {len(only26)} |")
    L.append(f"| 11/28만 해결 (b) | {len(only28)} |")
    L.append(f"| 둘 다 해결 | {len(both)} |")
    L.append(f"| 둘 다 미해결 | {len(neither)} |")
    L.append(f"| **갈린 수 a+b** | **{len(only26)+len(only28)}** |\n")
    L.append("## 저장소별\n")
    L.append("| 저장소 | n | 11/26 해결 | 11/28 해결 | a(11/26만) | b(11/28만) | 둘 다 | 둘 다 미해결 | a+b |\n|---|---|---|---|---|---|---|---|---|")
    for r in repos:
        d = per[r]
        L.append(f"| {r} | {d['n']} | {d['s26']} | {d['s28']} | {d['a']} | {d['b']} | {d['both']} | {d['neither']} | {d['a']+d['b']} |")
    L.append("")
    L.append(f"## 갈린 과제 id\n\n- 11/26만 해결 (a={len(only26)}): " + ", ".join(only26 or ["없음"]))
    L.append(f"- 11/28만 해결 (b={len(only28)}): " + ", ".join(only28 or ["없음"]))
    L.append("")
    L.append(f"입력: `{os.path.relpath(P26, ROOT)}`({len(a26)}행), `{os.path.relpath(P28, ROOT)}`({len(a28)}행), 과제 목록 `data/valset/valset_v4.txt`(108). 스크립트 `analysis/v4ab12/v10_vs_v10.py`.")
    txt = "\n".join(L) + "\n"
    open(OUT, "w").write(txt)
    print(txt)


if __name__ == "__main__":
    sys.exit(main())
