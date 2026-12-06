"""abv2_summary.py : abv2 커널 산출물 폴더(abv2/ 또는 그 상위) -> 요약 (kanban t_a91556d8). 로컬 CPU, 표준 라이브러리만.

사용: python analysis/abv2_summary.py <산출물 폴더> [--json out.json]
  산출물 폴더 = records.jsonl 이 있는 abv2/ 폴더(번들별 하위 폴더에 test_outputs/ 가 있으면 실패 분류에 쓴다).
출력: 번들별 해결 수(fastapi/rich 분리), 짝 표(둘 다/v9만/v10만/둘 다 실패)와 단측 부호검정 p, 과제당 agent_wall 평균·p50·p90 -> x120 투영,
      budget_hit 분포, 실패 5분류(번들 나란히). 짝이 완성된(두 번들 모두 status=done) 과제만 비교한다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "abv2"))
import abv2_lib as L  # noqa: E402

V9, V10 = L.BUNDLES
GATE_H = 8.4          # AGENTS §1-6: 12h x 70%
N_TASKS = 120         # 숨은 테스트 약 120과제
MEAN_OK_S = 3.5 * 60  # 결정 (a): 평균 <= 3.5분
FULL_RATE_OK = 0.25   # 결정 (a): 도구 28회를 다 쓰고 끝난 비율 >= 25%


def load(folder):
    folder = Path(folder)
    p = folder / "records.jsonl" if (folder / "records.jsonl").exists() else folder / "abv2" / "records.jsonl"
    base = p.parent
    recs = [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return base, recs


def pairs_of(recs):
    """짝이 완성된 과제만: {iid: {bundle: rec}}. 같은 (과제, 번들) 기록이 여럿이면 order_index 가 큰 것을 쓴다."""
    by = {}
    for r in sorted(recs, key=lambda r: r.get("order_index", 0)):
        by.setdefault(r["instance_id"], {})[r["bundle"]] = r
    return {i: d for i, d in by.items() if set(d) == set(L.BUNDLES) and all(x.get("status") == "done" for x in d.values())}


def repo_group(repo):
    r = (repo or "").lower()
    return "fastapi" if "fastapi" in r else "rich" if "rich" in r else "other"


def resolved_counts(pairs):
    out = {}
    for b in L.BUNDLES:
        c = {"total": 0, "fastapi": 0, "rich": 0, "other": 0, "n": len(pairs), "n_fastapi": 0, "n_rich": 0, "n_other": 0}
        for d in pairs.values():
            g = repo_group(d[b]["repo"])
            c["n_" + g] += 1
            if d[b]["resolved"]:
                c["total"] += 1
                c[g] += 1
        out[b] = c
    return out


def pair_table(pairs):
    both = v9o = v10o = neither = 0
    for d in pairs.values():
        a, b = d[V9]["resolved"], d[V10]["resolved"]
        if a and b:
            both += 1
        elif a:
            v9o += 1
        elif b:
            v10o += 1
        else:
            neither += 1
    return {"both": both, "v9_only": v9o, "v10_only": v10o, "neither": neither, "discordant": v9o + v10o,
            "delta_v10_minus_v9": v10o - v9o, "p_one_sided_v10_better": L.sign_test_one_sided(v10o, v9o),
            "p_one_sided_v9_better": L.sign_test_one_sided(v9o, v10o)}


def wall_stats(pairs):
    """과제당 agent_wall(초) 평균·p50·p90 (번들별, 짝이 완성된 과제만). x120 투영(시간)과 8.4h 게이트 비교."""
    out = {}
    for b in L.BUNDLES:
        w = [d[b]["agent_wall_s"] for d in pairs.values() if d[b].get("agent_wall_s") is not None]
        if not w:
            out[b] = None
            continue
        mean = sum(w) / len(w)
        out[b] = {"n": len(w), "mean_s": mean, "p50_s": L.percentile(w, 50), "p90_s": L.percentile(w, 90),
                  "proj_mean_x120_h": mean * N_TASKS / 3600, "proj_p50_x120_h": L.percentile(w, 50) * N_TASKS / 3600,
                  "proj_p90_x120_h": L.percentile(w, 90) * N_TASKS / 3600, "gate_h": GATE_H, "mean_within_gate": mean * N_TASKS / 3600 <= GATE_H}
    return out


def budget_dist(pairs):
    out = {}
    for b in L.BUNDLES:
        c = {"tool": 0, "time": 0, "turns": 0, "none": 0}
        for d in pairs.values():
            c[d[b]["budget_hit"]] = c.get(d[b]["budget_hit"], 0) + 1
        out[b] = c
    return out


def tool_full_rate(pairs, bundle=V9, limit=L.TOOL_LIMIT):
    """결정 (a) 보조: 도구 호출을 한도(28)까지 다 쓰고 끝난 과제 비율."""
    rs = [d[bundle] for d in pairs.values()]
    if not rs:
        return None
    k = sum(1 for r in rs if (r.get("tool_calls") or 0) >= limit)
    return {"n": len(rs), "used_all_tools": k, "rate": k / len(rs)}


def read_test_output(base, bundle, iid):
    p = Path(base) / bundle / "test_outputs" / f"{iid}.log"
    return p.read_text(errors="replace") if p.exists() else ""


def failure_classes(base, pairs):
    out, rows = {}, []
    for b in L.BUNDLES:
        c = {k: 0 for k in L.CLASSES}
        for iid, d in sorted(pairs.items()):
            r = d[b]
            cl = L.classify_failure(r, read_test_output(base, b, iid))
            if cl:
                c[cl] += 1
                rows.append({"instance_id": iid, "bundle": b, "class": cl, "log": r.get("log_path") or str(Path(base) / b / "logs" / f"{iid}.log")})
        out[b] = c
    return out, rows


def decision_a(wall, full):
    """결정 (a): 평균 <= 3.5분 이고 도구 28회 소진 비율 >= 25% 이면 'tool 28->40', 아니면 '예산 유지 + 실패 1위 겨냥 프롬프트'."""
    if not wall.get(V9) or not full:
        return None
    ok = wall[V9]["mean_s"] <= MEAN_OK_S and full["rate"] >= FULL_RATE_OK
    return {"v9_mean_s": wall[V9]["mean_s"], "mean_le_3.5min": wall[V9]["mean_s"] <= MEAN_OK_S, "tool_exhaust_rate": full["rate"],
            "rate_ge_25pct": full["rate"] >= FULL_RATE_OK, "next_candidate": "tool 28->40" if ok else "예산 유지, 실패 분류 1위 겨냥 프롬프트 변경"}


def decision_b(pt, rc):
    """결정 (b): 짝 과제에서 v10 해결 수 - v9 해결 수 <= -2 이면 v10 제출 안 함, 아니면 LB 1회 확인."""
    d = rc[V10]["total"] - rc[V9]["total"]
    return {"v10_minus_v9": d, "rule": "<= -2", "submit_v10": not (d <= -2), "note": "d<=-2 이면 v10 제출 안 함, 아니면 LB 1회로 확인(AGENTS §1-4 '개선' 판정은 하지 않음)"}


def summarize(folder):
    base, recs = load(folder)
    pairs = pairs_of(recs)
    rc = resolved_counts(pairs)
    wall = wall_stats(pairs)
    full = tool_full_rate(pairs)
    pt = pair_table(pairs)
    fc, rows = failure_classes(base, pairs)
    return {"records": len(recs), "complete_pairs": len(pairs), "excluded_incomplete": sorted({r["instance_id"] for r in recs} - set(pairs)),
            "resolved": rc, "pair_table": pt, "agent_wall": wall, "budget_hit": budget_dist(pairs), "v9_tool_full": full,
            "failure_classes": fc, "failure_rows": rows, "decision_a": decision_a(wall, full), "decision_b": decision_b(pt, rc)}


def render(s):
    L_ = []
    p = L_.append
    p(f"완성된 짝 {s['complete_pairs']} (기록 {s['records']}행), 짝 불완전로 제외한 과제 {len(s['excluded_incomplete'])}: {s['excluded_incomplete']}")
    for b in L.BUNDLES:
        c = s["resolved"][b]
        p(f"[{b}] 해결 {c['total']}/{c['n']}  fastapi {c['fastapi']}/{c['n_fastapi']}  rich {c['rich']}/{c['n_rich']}  other {c['other']}/{c['n_other']}")
    t = s["pair_table"]
    p(f"짝 표: 둘 다 {t['both']} / v9만 {t['v9_only']} / v10만 {t['v10_only']} / 둘 다 실패 {t['neither']} (갈린 {t['discordant']})")
    p(f"부호검정 단측 p(v10>v9)={t['p_one_sided_v10_better']:.4f}  p(v9>v10)={t['p_one_sided_v9_better']:.4f}  Δ(v10-v9)={t['delta_v10_minus_v9']}")
    for b in L.BUNDLES:
        w = s["agent_wall"][b]
        if w:
            p(f"[{b}] agent_wall 평균 {w['mean_s']:.1f}s p50 {w['p50_s']:.1f}s p90 {w['p90_s']:.1f}s -> x120: 평균 {w['proj_mean_x120_h']:.2f}h p50 {w['proj_p50_x120_h']:.2f}h p90 {w['proj_p90_x120_h']:.2f}h (게이트 {GATE_H}h)")
    p(f"budget_hit: {json.dumps(s['budget_hit'], ensure_ascii=False)}")
    p(f"실패 분류: {json.dumps(s['failure_classes'], ensure_ascii=False)}")
    p(f"결정(a): {json.dumps(s['decision_a'], ensure_ascii=False)}")
    p(f"결정(b): {json.dumps(s['decision_b'], ensure_ascii=False)}")
    return "\n".join(L_)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    summ = summarize(sys.argv[1])
    print(render(summ))
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(summ, indent=2, ensure_ascii=False), encoding="utf-8")
