"""lorabench_summary.py : G-1 어댑터 속도 측정 판정 (kanban t_3042a301, 설계 t_ab5c0cfd §판정 — 사전 등록, 수치 변경 금지). 표준 라이브러리만.

사용: python analysis/lorabench_summary.py <records.jsonl> <attach.json> [--out summary.json] [--f 0.992] [--recompute-f]
  records.jsonl : 커널이 쓴 요청 단위 기록(src/lorabench/lorabench_lib.make_record 형식; arm = A0|A1|A2|S1base, round = m(본)|r(반복))
  attach.json   : 부착 확인 기록(커널 lorabench_attach.json). 없으면 부착 실패로 본다.
커널이 이 파일을 그대로 내장해 끝에서 같은 판정을 낸다.

== 정의 (사전 등록) ==
R(arm)  = Σ t(arm) / Σ t(A0)  — 같은 요청((trace, step))끼리 짝지어 계산한다. arm = A1(attention LoRA), A2(attention+MLP LoRA).
          짝 = 본 측정(round=m)에서 두 arm 모두 ok 이고 completion_tokens 가 기록값(expect_completion)과 같은 요청.
          completion 이 기록값과 다른 요청이 한쪽이라도 있으면 그 짝은 R 에서 뺀다(출력 길이가 달라지면 시간 비교가 무효). 개수는 arm 별로 보고한다.
          R_all 은 불일치 짝까지 포함한 참고값.
f       = abv2 v10_temp10 34 트레이스에서 에이전트 시간 중 LLM 호출이 차지한 비율(합산 비율). 정의: src/lorabench/lorabench_lib.py 머리말.
          실측(GPU 전 확정값): F_ABV2. --recompute-f 로 ~/.hermes/.../gemma_abv2_out/abv2 트레이스에서 다시 계산해 대조한다.
T(arm)  = 1 + f·(R(arm) − 1)  — 과제당 시간 비 추정. 관문: T ≤ 1.10 (AGENTS §1-6, 사용자 결정 2026-11-01).
결정 (우선순위 순):
  부착 확인 실패(로드 안 됨 / 어댑터명 미사용 / 하네스 오류 > 0 / 도구 호출 0)  -> ABORT_ATTACH  "원인을 밝히기 전까지 다음 단계로 가지 않는다"
  A1 또는 A2 의 유효한 짝이 0 (측정 무효)                                      -> ABORT_INVALID 같은 문구(원인 확인 전 중단). 설계의 4가지 밖이므로 따로 표시한다.
  A1, A2 모두 T ≤ 1.10 -> A2 / A1 만 통과 -> A1 / 둘 다 초과 -> END(LoRA v2 종료) / A2 만 통과(비정상: A2 ⊃ A1 연산) -> A2 + 이상 표시
참고 출력(결정에 쓰지 않음): 프롬프트 길이 구간별 R(<6k / 6~12k / >12k, A0 서버 prompt_tokens 기준), completion 불일치 수,
  반복 잡음(트레이스 1을 A0·A1 로 한 번씩 더; 본 대비 차이 3% 초과면 "측정 잡음 큼"), S1-base 대 A0, 짝 커버리지.
"""
import json
import math
import sys
from pathlib import Path

GATE = 1.10
NOISE_LIMIT = 0.03
F_ABV2 = 0.991907244857968      # 34 트레이스 합산 비율: LLM 8928.24 s / 총 9001.08 s (analysis/lorabench_f.json). 참고 f_task(분모 = 셋업·검증 포함 과제 시간) 0.9215
BINS = ((0, 6000, "<6k"), (6000, 12000, "6~12k"), (12000, 10 ** 9, ">12k"))
ARMS = ("A1", "A2")
DECISION_TEXT = {
    "A2": "A1·A2 모두 T ≤ 1.10 -> A2(attention+MLP)로 간다",
    "A1": "A1만 T ≤ 1.10 -> A1(attention만)으로 간다",
    "END": "A1·A2 모두 T > 1.10 -> LoRA v2 종료. 데이터 작업을 하지 않는다",
    "ABORT_ATTACH": "부착 확인 실패 -> 속도 결과와 관계없이 원인을 밝히기 전까지 다음 단계로 가지 않는다",
    "ABORT_INVALID": "측정 무효(유효한 짝 없음) -> 원인을 밝히기 전까지 다음 단계로 가지 않는다",
}


# ------------------------------------------------------------------ 입력
def load_records(path):
    return [json.loads(ln) for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]


def index_main(records, arm, rnd="m"):
    """(trace, step) -> 기록. 같은 키가 여럿이면 마지막 것."""
    return {(r["trace"], r["step"]): r for r in records if r.get("arm") == arm and r.get("round", "m") == rnd and not r.get("warmup")}


def _good(r):
    return bool(r and r.get("ok") and r.get("completion_match"))


# ------------------------------------------------------------------ R, T
def pair_stats(a0, arm_idx, keys=None):
    """짝지은 합. 반환 dict(n_planned, n_pairs, n_both_ok, n_excluded_mismatch, n_missing, sum_a0, sum_arm, R, sum_a0_all, sum_arm_all, R_all)."""
    keys = sorted(keys if keys is not None else a0)
    s0 = s1 = s0a = s1a = 0.0
    n_pairs = n_both_ok = n_excl = n_missing = 0
    for k in keys:
        x, y = a0.get(k), arm_idx.get(k)
        if y is None or x is None:
            n_missing += 1
            continue
        if not (x.get("ok") and y.get("ok")):
            n_missing += 1
            continue
        n_both_ok += 1
        s0a += x["seconds"]
        s1a += y["seconds"]
        if _good(x) and _good(y):
            n_pairs += 1
            s0 += x["seconds"]
            s1 += y["seconds"]
        else:
            n_excl += 1
    return dict(n_planned=len(keys), n_pairs=n_pairs, n_both_ok=n_both_ok, n_excluded_mismatch=n_excl, n_missing=n_missing,
                sum_a0=s0, sum_arm=s1, R=(s1 / s0) if s0 > 0 else None, sum_a0_all=s0a, sum_arm_all=s1a, R_all=(s1a / s0a) if s0a > 0 else None)


def t_of(R, f):
    return None if R is None else 1.0 + f * (R - 1.0)


def bin_label(tokens):
    for lo, hi, name in BINS:
        if lo <= tokens < hi:
            return name
    return BINS[-1][2]


def r_by_bin(a0, arm_idx):
    out = {}
    for _, _, name in BINS:
        keys = [k for k, r in a0.items() if r.get("prompt_tokens") is not None and bin_label(r["prompt_tokens"]) == name]
        st = pair_stats(a0, arm_idx, keys)
        out[name] = dict(n_pairs=st["n_pairs"], n_planned=st["n_planned"], R=st["R"])
    return out


def mismatch_counts(records):
    """arm 별 (본 측정) 기록 수 / ok 아님 / completion 불일치(ok 인데 기록값과 다름)."""
    out = {}
    for r in records:
        if r.get("warmup") or r.get("round", "m") != "m":
            continue
        d = out.setdefault(r["arm"], dict(n=0, not_ok=0, completion_mismatch=0))
        d["n"] += 1
        if not r.get("ok"):
            d["not_ok"] += 1
        elif not r.get("completion_match"):
            d["completion_mismatch"] += 1
    return out


def repeat_noise(records):
    """반복 확인: 트레이스 1 을 A0·A1 로 한 번씩 더(round=r). 본(m) 과 같은 요청끼리 Σt 비교. 반환 {arm: dict(ratio, diff, n_pairs)} + noisy."""
    out, noisy = {}, False
    for arm in ("A0", "A1"):
        rep = index_main(records, arm, "r")
        if not rep:
            continue
        main = index_main(records, arm, "m")
        keys = [k for k in rep if k in main]
        s_m = s_r = 0.0
        n = 0
        for k in keys:
            if _good(main[k]) and _good(rep[k]):
                s_m += main[k]["seconds"]
                s_r += rep[k]["seconds"]
                n += 1
        if n and s_m > 0:
            ratio = s_r / s_m
            out[arm] = dict(ratio=ratio, diff=abs(ratio - 1.0), n_pairs=n, trace=sorted({k[0] for k in keys})[0] if keys else None)
            noisy |= abs(ratio - 1.0) > NOISE_LIMIT
    return dict(per_arm=out, noisy=noisy, text=("측정 잡음 큼" if noisy else ("반복 차이 3% 이내" if out else "반복 확인 없음(시간 가드로 건너뜀 또는 미실행)")))


# ------------------------------------------------------------------ 부착 확인 판정
def attach_verdict(attach):
    """attach: 커널 lorabench_attach.json (dict) 또는 None. -> (ok, reasons[list])"""
    if not attach:
        return False, ["부착 확인 기록 없음"]
    reasons = []
    if attach.get("server_started") is False:
        reasons.append("S1 서버 기동 실패: " + str(attach.get("server_error"))[:200])
    if not attach.get("lora_loaded"):
        reasons.append("LoRA 로드 확인 안 됨")
    if not attach.get("adapter_name_used"):
        reasons.append("하네스 요청이 어댑터 이름을 쓰지 않음")
    if (attach.get("harness_errors") or 0) > 0:
        reasons.append(f"하네스 오류 {attach.get('harness_errors')}건")
    tasks = attach.get("tasks") or []
    if not tasks:
        reasons.append("부착 확인 과제 결과 없음")
    elif any((t.get("tool_calls") or 0) < 1 for t in tasks):
        reasons.append("도구 호출 0인 과제 있음")
    return (not reasons), reasons


# ------------------------------------------------------------------ 종합
def decide(attach_ok, T):
    """T: {'A1': float|None, 'A2': float|None} -> (key, text, anomaly)"""
    if not attach_ok:
        return "ABORT_ATTACH", DECISION_TEXT["ABORT_ATTACH"], None
    if T.get("A1") is None or T.get("A2") is None:
        return "ABORT_INVALID", DECISION_TEXT["ABORT_INVALID"], None
    p1, p2 = T["A1"] <= GATE + 1e-12, T["A2"] <= GATE + 1e-12
    if p1 and p2:
        return "A2", DECISION_TEXT["A2"], None
    if p1:
        return "A1", DECISION_TEXT["A1"], None
    if p2:
        return "A2", DECISION_TEXT["A2"], "이상: A1 은 초과인데 A2 가 통과(A2 가 연산이 더 많음) — 측정 잡음 의심, 반복 확인 권장"
    return "END", DECISION_TEXT["END"], None


def summarize(records, attach, f=F_ABV2):
    a0 = index_main(records, "A0")
    arms = {a: index_main(records, a) for a in ARMS}
    stats = {a: pair_stats(a0, arms[a]) for a in ARMS}
    T = {a: t_of(stats[a]["R"], f) for a in ARMS}
    T_all = {a: t_of(stats[a]["R_all"], f) for a in ARMS}
    ok, reasons = attach_verdict(attach)
    key, text, anomaly = decide(ok, T)
    base = index_main(records, "S1base")
    base_stats = pair_stats(a0, base) if base else None
    cov = {a: (stats[a]["n_pairs"] / stats[a]["n_planned"] if stats[a]["n_planned"] else None) for a in ARMS}
    return dict(
        decision=key, decision_text=text, anomaly=anomaly, gate=GATE, f=f, attach_ok=ok, attach_reasons=reasons,
        R={a: stats[a]["R"] for a in ARMS}, T={a: T[a] for a in ARMS}, R_all={a: stats[a]["R_all"] for a in ARMS}, T_all={a: T_all[a] for a in ARMS},
        pairs={a: {k: v for k, v in stats[a].items() if k not in ("R", "R_all")} for a in ARMS}, coverage=cov,
        by_prompt_len={a: r_by_bin(a0, arms[a]) for a in ARMS}, mismatch=mismatch_counts(records),
        repeat_noise=repeat_noise(records),
        s1_base_vs_a0=None if not base_stats else dict(R=base_stats["R"], n_pairs=base_stats["n_pairs"], note="S1 서버에 어댑터 없이 보낸 요청 / S0 의 A0 (참고: 어댑터 플래그만 켠 서버의 비용)"),
        warnings=([f"{a} 짝 커버리지 {cov[a]:.0%} (< 100%)" for a in ARMS if cov[a] is not None and cov[a] < 1.0] + ([anomaly] if anomaly else [])),
    )


def _fmt(x, nd=4):
    return "n/a" if x is None or (isinstance(x, float) and not math.isfinite(x)) else f"{x:.{nd}f}"


def print_report(S, file=None):
    p = lambda *a: print(*a, file=file or sys.stdout, flush=True)  # noqa: E731
    p("=" * 78)
    p(f"G-1 LoRA 속도 측정 판정 (관문 T ≤ {S['gate']}, f = {S['f']:.4f})")
    p(f"부착 확인: {'OK' if S['attach_ok'] else 'FAIL ' + '; '.join(S['attach_reasons'])}")
    for a in ARMS:
        pr = S["pairs"][a]
        p(f"  {a}: R={_fmt(S['R'][a])}  T={_fmt(S['T'][a])}  (짝 {pr['n_pairs']}/{pr['n_planned']}, 불일치 제외 {pr['n_excluded_mismatch']}, 결측 {pr['n_missing']};"
          f" 불일치 포함 R_all={_fmt(S['R_all'][a])} T_all={_fmt(S['T_all'][a])})")
        p("     프롬프트 길이 구간별 R: " + ", ".join(f"{k}={_fmt(v['R'])}(n={v['n_pairs']})" for k, v in S["by_prompt_len"][a].items()))
    p("  completion 불일치(arm별): " + json.dumps(S["mismatch"], ensure_ascii=False))
    p("  반복 잡음: " + S["repeat_noise"]["text"] + " " + json.dumps({k: round(v["diff"], 4) for k, v in S["repeat_noise"]["per_arm"].items()}))
    if S["s1_base_vs_a0"]:
        p(f"  S1-base 대 A0: R={_fmt(S['s1_base_vs_a0']['R'])} (n={S['s1_base_vs_a0']['n_pairs']}, 참고)")
    for w in S["warnings"]:
        p("  경고:", w)
    p(f"결정: [{S['decision']}] {S['decision_text']}")
    p("=" * 78)


def recompute_f():
    import glob
    import os
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "lorabench"))
    import lorabench_lib as LB
    base = os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2/v10_temp10/traces")
    traces = [json.load(open(p, encoding="utf-8"))["steps"] for p in sorted(glob.glob(base + "/trace_*.json"))]
    return LB.compute_f(traces)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("records", nargs="?")
    ap.add_argument("attach", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--f", type=float, default=F_ABV2)
    ap.add_argument("--recompute-f", action="store_true")
    a = ap.parse_args(argv)
    if a.recompute_f:
        r = recompute_f()
        print(f"f 재계산 = {r['f']:.15f} (LLM {r['llm_s']} s / 총 {r['total_s']} s, 트레이스 {r['n_traces']}, LLM 호출 {r['n_llm_calls']}); 고정값 F_ABV2 = {F_ABV2} -> {'일치' if abs(r['f'] - F_ABV2) < 1e-12 else '불일치'}")
        if not a.records:
            return 0
    recs = load_records(a.records)
    attach = json.loads(Path(a.attach).read_text(encoding="utf-8")) if a.attach and Path(a.attach).exists() else None
    S = summarize(recs, attach, a.f)
    print_report(S)
    if a.out:
        Path(a.out).write_text(json.dumps(S, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
