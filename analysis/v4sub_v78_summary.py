"""analysis/v4sub_v78_summary.py : v78 대 v10 V4 GPU A/B(앞 64과제 = 카드 t_e2892d31, 108과제 전부 = 카드 t_7fff80d2)의 채점·집계·판정 (설계 t_2aef2d8f). CPU·로컬 Docker 만. 정답 패치 본문은 출력하지 않는다.

입력
  --k1, --k2 (또는 --kernels DIR DIR ...)  커널 출력 폴더. 개수는 --n-kernels(기본 2). 각 폴더에 harness_records.jsonl, v4sub_kernel_summary.json, harness/<팔>/{patches,logs}/ 가 있다. 팔 이름: base(=v10_temp10), v78.
  --n-tasks     과제 수 = src/v4full_pick.py 순서의 앞 N개(64: 커널 v4sub_v78_k1/k2, 108: 커널 v4full_v78_k1/k2). 기본 64.
  --grade-base, --grade-v78   로컬 V4 채점 결과 jsonl (grade_patches_v3.py 출력). 기본 results/v4sub_v78/(64) 또는 results/v4full_v78/(108). --run-grade 를 주면 먼저 채점기를 돌려 만든다(Docker 필요, 이어하기 지원).
채점 (--run-grade): .venv/bin/python src/grade_patches_v3.py --patches-dir <팔별 모은 패치 폴더> --out <grade> --v4-envs configs/valset_v4_envs.json  (커널의 resolved 는 판정에 쓰지 않는다, AGENTS §1-3)
판정 (사전 등록, 결과를 보기 전에 고정; 카드 t_e2892d31, t_7fff80d2)
  짝 = 두 팔 모두 실행됐고(skipped_time_guard·cut_by_time_guard·기록 없음 제외) 채점 가능한 과제. Δ = v78 해결 − v10 해결(완료된 짝), W = v78만 해결, L = v10만 해결.
  미검증: 완료된 짝 < 과제 수의 75%(64 → 48, 108 → 81) 또는 조작 확인(어댑터 적재 + 출력 2/2 다름, 번들 sha) 실패.   그 외:
  PASS : Δ ≥ +3 이고 단측 정확 부호검정 p(W, L) < 0.10
  HARM : L − W ≥ 3 이고 v10 쪽 단측 정확 부호검정 p(L, W) < 0.10   (대칭. "Δ ≤ −3" 만 쓰면 효과 0 에서 n=108 일 때 13.4% 가 HARM 으로 나온다)
  그 사이 : 차이 없음(검출 한계 밖 = 미검증이지 효과 없음이 아니다).
  108과제 전부면 AGENTS §1-1 의 V4 108 이다. 시간 가드로 빠진 짝이 있으면 "V4 n=<완료된 짝 수>" 로 표시한다(출력 첫 줄). 64과제는 V4 부분집합 판정이며 정식 §1-4 판정이 아니다.
보고만 하는 항목: 짝별 에이전트 시간 비율(평균·중앙, 1.15 초과면 v78 2회차 전에 12h 위험 재계산), 빈 패치, 하네스 오류, 도구 상한 도달 수, 쿼터 추정(= 2 × 커널 경과시간 합, 추정).
부록: 잡음 대조군(과거 v10 V4 채점 9회 파일에서 같은 과제끼리 모든 짝), 검정력 표(잡음 모형 + 새로 푼 과제 비율 효과; 정확 계산 + 4,000회 모의; 카드 값 ± 0.03 재현 확인).
후보 단독 팔 모드 (카드 t_83f4519f; --candidate v69|v46|v12): 이미 LB 에 낸 후보 번들 하나만 커널로 돌리고(kernels/v4one_<후보>_k1/k2), v10 쪽은 기존 기록과 과제별로 짝짓는다.
  --k1/--k2 = 후보 커널 출력(팔 이름 = 후보 키), --base-kernels = v10 기록 커널 출력(기본 data/v4full_v78_gpu/k1 k2), --grade-base = 기존 v10 채점(기본 results/v4full_v78/v4_grade_base.jsonl),
  --grade-cand = 후보 채점(기본 results/v4one_<후보>/v4_grade_<후보>.jsonl), --run-grade = 후보 패치만 채점(v10 은 다시 채점하지 않음). 판정 규칙·출력 형식은 위와 같고 v78 자리에 후보 이름이 들어간다.
  추가 미검증 조건(사전 등록, 카드 t_83f4519f): 하네스 오류(두 팔 합계: 하네스 예외 status=exception + 채점기 harness_error) ≥ 10. 조작 확인 자리는 음성 확인: 커널의 served ids 에 어댑터가 없음 + 번들 sha 일치.
사용: .venv/bin/python analysis/v4sub_v78_summary.py --k1 <dir> --k2 <dir> [--n-tasks 108] [--run-grade] [--json out.json]
      .venv/bin/python analysis/v4sub_v78_summary.py --candidate v69 --k1 <dir> --k2 <dir> --n-tasks 108 [--run-grade]
      .venv/bin/python analysis/v4sub_v78_summary.py --ab-arm v12 --k1 <dir> --k2 <dir> --n-tasks 108 [--run-grade]
      .venv/bin/python analysis/v4sub_v78_summary.py --power-only [--n-tasks 108]      (잡음 대조군·검정력 표만; 커널 출력 없이)
같은 커널 A/B 모드 (카드 t_149d4ef8; --ab-arm v12): kernels/v4ab12_k1/k2 한 쌍이 두 팔(base = v10_temp10, v12 = v12_noscratch)을 번갈아 돌린 출력을 읽는다. 후보 팔 이름만 인자(--ab-arm)다.
  판정 규칙·출력 형식은 위와 같다(v78 자리에 후보 이름). 미검증 조건에 하네스 오류(두 팔 합계) ≥ 10 이 더해진다(사전 등록). 조작 확인 자리는 음성 확인(두 팔 모두 served ids 에 어댑터 없음 + 두 번들 sha 일치).
  기본 경로: 채점 results/v4ab12/v4_grade_base.jsonl, v4_grade_<후보>.jsonl (--grade-base / --grade-cand 로 바꿈), --run-grade 는 두 팔 패치를 모두 채점한다.
  보고만 하는 항목(판정 무관): 팔별 생성 속도(완성 토큰/초 중앙값; trace 의 completion_tokens 합 ÷ 에이전트 시간) 의 비, 과제당 평균 에이전트 시간의 비.
"""
import argparse
import glob
import itertools
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
from math import comb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import v4full_summary as V  # noqa: E402
from make_v4sub_v78_kernel import ONE_SETS  # noqa: E402  (candidate bundle names / zip shas of the single-arm kernels)

ARMS = ("base", "v78")
CAND = {"mode": False, "label": "v78", "key": None}   # 후보 단독 팔 모드에서 main() 이 채운다: v78 자리(두 번째 팔)에 후보 이름이 표시된다. 기본 모드(v78 대 v10)는 출력이 그대로다.
AB = {"mode": False}                                  # 같은 커널 A/B 모드(--ab-arm, 카드 t_149d4ef8): 두 팔이 한 커널 쌍에서 나온다. CAND 의 label/key 는 후보 이름으로 채워진다(mode 는 False 그대로).
CANDIDATES = {v["key"]: v for v in ONE_SETS.values()}   # v69 / v46 / v12 -> {cand, sha, ...}
HARNESS_ERR_LIMIT = 10                    # 후보 단독 팔 모드: 하네스 오류(두 팔 합계)가 이 값 이상이면 미검증 (카드 t_83f4519f)
N_TASKS_DEFAULT = 64                       # 기본값 = 앞 64과제(카드 t_e2892d31). 108 은 --n-tasks 108 (카드 t_7fff80d2)
MIN_PAIR_FRAC = 0.75                       # 완료된 짝 하한 = 과제 수의 75% (64 → 48, 108 → 81)
PASS_DELTA, PASS_P = 3, 0.10
HARM_LMW, HARM_P = 3, 0.10                 # 대칭 HARM: L − W ≥ 3 이고 v10 쪽 단측 정확 부호검정 p < 0.10 (카드 t_7fff80d2)
TIME_RATIO_WARN = 1.15
BASE_SHA = "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08"
V78_SHA = "c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e"
# 카드에 적힌 검정력 값. n 별로 다르다. 재현 허용 오차 ±0.03: PASS 의 세 점(0 / +1.45 / +4.7pp)과 HARM(대칭 규칙)의 두 점(−3pp / 0) 모두에 적용한다.
#   n=64 : PASS 는 t_e2892d31 카드(reviewer 11/26 모의 4,000회), HARM 은 t_7fff80d2 카드의 대칭 규칙 값.   n=108 : t_7fff80d2 카드.
CARD_POWER = {
    64: {"pass": {0.0: 0.017, 0.0145: 0.068, 0.03: 0.164, 0.047: 0.303, 0.06: 0.418}, "harm": {-0.03: 0.15, 0.0: 0.016}},
    108: {"pass": {0.0: 0.035, 0.0145: 0.138, 0.047: 0.51}, "harm": {-0.03: 0.294, 0.0: 0.035}},
}
POWER_TOL = 0.03
POWER_REQUIRED_PASS = (0.0, 0.0145, 0.047)
POWER_REQUIRED_HARM = (-0.03, 0.0)
POWER_EXTRA_EFFECTS = (0.03, 0.06)         # 카드 값이 없어도 표에 싣는 효과(정보용)
MC_REPS, MC_SEED = 4000, 20261126
NOISE_PAIRS_CARD, NOISE_DISAGREE_CARD, NOISE_RATE_CARD = 206, 10, 0.421


# ----------------------------------------------------------------------------------------------- 통계
def sign_test_p(w, l):
    """단측 정확 부호검정: H0 = 갈린 과제에서 v78 이 이길 확률 0.5. p = P(X >= w), X ~ Bin(w+l, 1/2). 갈림 0 이면 1.0."""
    n = w + l
    if n == 0:
        return 1.0
    return sum(comb(n, k) for k in range(w, n + 1)) / 2 ** n


def min_pairs_for(n_total):
    """완료된 짝 하한 = 과제 수의 75% (올림). 64 → 48, 108 → 81. n_total 을 모르면 64 과제 기준 48."""
    return 48 if n_total is None else -(-3 * int(n_total) // 4)


def judge(n_pairs, w, l, manip_ok=True, min_pairs=None, n_total=None, harness_errors=None, max_harness_errors=None):
    """사전 등록 판정. 반환 {verdict, delta, p, p_harm, w, l, n_pairs, min_pairs, reason}.
    순서: 미검증(조작 확인·짝 수) → PASS → HARM → 차이 없음.
      PASS : Δ = W − L ≥ +3 이고 단측 정확 부호검정 p(W, L) < 0.10
      HARM : L − W ≥ 3 이고 v10 쪽 단측 정확 부호검정 p(L, W) < 0.10 (대칭; Δ ≤ −3 만으로는 효과 0 에서 n=108 일 때 13.4% 가 HARM 이 된다)
      미검증: 완료된 짝 < min_pairs(기본: n_total 의 75%, n_total 이 없으면 48) 또는 조작 확인 실패.
      후보 단독 팔 모드(카드 t_83f4519f)만: harness_errors >= max_harness_errors(10) 도 미검증."""
    mp = min_pairs if min_pairs is not None else min_pairs_for(n_total)
    d, p, ph = w - l, sign_test_p(w, l), sign_test_p(l, w)
    out = {"n_pairs": n_pairs, "w": w, "l": l, "delta": d, "p": p, "p_harm": ph, "min_pairs": mp}
    if not manip_ok:
        out.update(verdict="미검증", reason="조작 확인 실패(어댑터가 적재되지 않았거나 출력이 같거나 번들 sha 불일치, 또는 확인 기록 없음)")
    elif n_pairs < mp:
        out.update(verdict="미검증", reason=f"완료된 짝 {n_pairs} < {mp}")
    elif max_harness_errors is not None and harness_errors is not None and harness_errors >= max_harness_errors:
        out.update(verdict="미검증", reason=f"하네스 오류 {harness_errors} ≥ {max_harness_errors}")
    elif d >= PASS_DELTA and p < PASS_P:
        out.update(verdict="PASS", reason=f"Δ {d:+d} ≥ +{PASS_DELTA}, p {p:.4f} < {PASS_P}")
    elif -d >= HARM_LMW and ph < HARM_P:
        out.update(verdict="HARM", reason=f"L−W {-d} ≥ {HARM_LMW}, v10 쪽 p {ph:.4f} < {HARM_P}")
    else:
        out.update(verdict="차이 없음", reason=f"Δ {d:+d}, W={w} L={l}, p({CAND['label']} 우세) {p:.4f}, p(v10 우세) {ph:.4f} (PASS 는 Δ ≥ +{PASS_DELTA} 이고 p < {PASS_P}; HARM 은 L−W ≥ {HARM_LMW} 이고 v10 쪽 p < {HARM_P}). 검출 한계 밖 = 미검증이지 효과 없음이 아니다")
    return out


def pair_outcomes(pairs):
    """pairs: {iid: (base_resolved, v78_resolved)} -> (w, l, both, neither)."""
    w = sum(1 for b, v in pairs.values() if v and not b)
    l = sum(1 for b, v in pairs.values() if b and not v)
    both = sum(1 for b, v in pairs.values() if b and v)
    return w, l, both, len(pairs) - w - l - both


# ----------------------------------------------------------------------------------------------- 잡음 대조군·검정력
def history_runs(files=None):
    """과거 v10 V4 채점 파일 1개 = 1회 실행. -> [{iid: resolved}] (harness_error 행 제외)."""
    out = []
    for f in (files if files is not None else V.default_history_files()):
        out.append({i: bool(r.get("resolved")) for i, r in V.load_grades(f).items() if not r.get("harness_error")})
    return out


def noise_control(runs):
    """같은 과제의 실행들끼리 모든 짝(C(k,2)) -> {n_pairs, n_disagree, disagree_rate, resolved_rate_all_runs, resolved_rate_pair_weighted, n_runs, n_tasks}."""
    by = {}
    for d in runs:
        for t, v in d.items():
            by.setdefault(t, []).append(v)
    n = dis = 0
    pair_vals = []
    for v in by.values():
        for a, b in itertools.combinations(v, 2):
            n += 1
            dis += a != b
            pair_vals.append((a + b) / 2)
    allv = [x for v in by.values() for x in v]
    return {"n_pairs": n, "n_disagree": dis, "disagree_rate": dis / n if n else None, "n_runs": len(runs), "n_tasks": len(by),
            "resolved_rate_all_runs": sum(allv) / len(allv) if allv else None, "resolved_rate_pair_weighted": sum(pair_vals) / len(pair_vals) if pair_vals else None}


def power_exact(effect, q, n=64):
    """잡음 모형: 과제마다 독립으로 P(W) = q/2 + max(e,0), P(L) = q/2 + max(-e,0), 나머지는 동률(q = 같은 과제 두 번 사이 갈릴 확률 = 잡음 대조군 비율).
    n 과제의 (W, L) 다항분포를 모두 세어 판정 확률을 정확히 계산한다(n 과제 전부가 완료된 짝). -> {"PASS","HARM","차이 없음"}."""
    pw, pl = q / 2 + max(effect, 0.0), q / 2 + max(-effect, 0.0)
    pt = 1 - pw - pl
    assert pt >= 0
    res = {"PASS": 0.0, "HARM": 0.0, "차이 없음": 0.0}
    for w in range(n + 1):
        for l in range(n - w + 1):
            pr = comb(n, w) * comb(n - w, l) * pw ** w * pl ** l * pt ** (n - w - l)
            res[judge(n, w, l, True, n_total=n)["verdict"]] += pr
    return res


def power_mc(effect, q, n=64, reps=MC_REPS, seed=MC_SEED):
    rng = random.Random(seed)
    pw, pl = q / 2 + max(effect, 0.0), q / 2 + max(-effect, 0.0)
    res = {"PASS": 0, "HARM": 0, "차이 없음": 0}
    for _ in range(reps):
        w = l = 0
        for _ in range(n):
            u = rng.random()
            if u < pw:
                w += 1
            elif u < pw + pl:
                l += 1
        res[judge(n, w, l, True, n_total=n)["verdict"]] += 1
    return {k: v / reps for k, v in res.items()}


def power_table(q, n=64):
    """-> (rows, ok). ok = 카드 값이 있는 필수 점(PASS 세 점, HARM 두 점)의 정확 계산이 모두 카드 ± POWER_TOL 안. 카드 값이 없는 n 이면 ok = None."""
    card = CARD_POWER.get(n)
    rows = []
    effects = sorted(set(POWER_EXTRA_EFFECTS) | (set(card["pass"]) | set(card["harm"]) if card else set()))
    for e in effects:
        ex, mc = power_exact(e, q, n), power_mc(e, q, n)
        cp = card["pass"].get(e) if card else None
        ch = card["harm"].get(e) if card else None
        row = {"effect": e, "exact": ex, "mc": mc, "card_pass": cp, "card_harm": ch}
        row["pass_diff_exact"] = None if cp is None else round(ex["PASS"] - cp, 4)
        row["harm_diff_exact"] = None if ch is None else round(ex["HARM"] - ch, 4)
        rows.append(row)
    if not card:
        return rows, None
    ok = all(abs(r["pass_diff_exact"]) <= POWER_TOL for r in rows if r["effect"] in POWER_REQUIRED_PASS and r["pass_diff_exact"] is not None)
    ok = ok and all(abs(r["harm_diff_exact"]) <= POWER_TOL for r in rows if r["effect"] in POWER_REQUIRED_HARM and r["harm_diff_exact"] is not None)
    ok = ok and all(any(r["effect"] == e for r in rows) for e in POWER_REQUIRED_PASS + POWER_REQUIRED_HARM)
    return rows, ok


# ----------------------------------------------------------------------------------------------- 커널 출력 읽기
def read_kernel(kdir):
    """한 커널 출력 폴더 -> {dir, records, summary, meta}. 파일이 없으면 빈 값(조작 확인 기록 없음 = 미검증으로 이어진다)."""
    recs = V.load_jsonl(os.path.join(kdir, "harness_records.jsonl")) if kdir else []
    summ = {}
    for name in ("v4sub_kernel_summary.json", "v4one_kernel_summary.json", "v4ab12_kernel_summary.json"):
        p = os.path.join(kdir, name) if kdir else None
        if p and os.path.exists(p):
            summ = json.load(open(p, encoding="utf-8"))
    return {"dir": kdir, "records": recs, "summary": summ}


def check_task_lists(kernels, task_ids, ap):
    """summary 가 있는 커널들의 task_ids 가 --n-tasks 의 기대 목록(order()[:n])과 정확히 같은지 본다. 다르면 ap.error(종료 코드 2).
    summary 없는 커널(중간 ABORT)은 뺀다(조작 확인 실패 -> 미검증으로 이어짐). 같은 과제가 두 커널에 있거나 기대 목록 밖 과제가 있으면 항상 거부한다."""
    expect, seen, n_with = set(task_ids), {}, 0
    for i, k in enumerate(kernels, 1):
        ids = k["summary"].get("task_ids") if k["summary"] else None
        if ids is None:
            continue
        n_with += 1
        for t in ids:
            seen.setdefault(t, []).append(i)
    if not n_with:
        return
    dup = sorted(t for t, ks in seen.items() if len(ks) > 1)
    if dup:
        ap.error(f"커널끼리 과제가 겹친다({len(dup)}개, 예 {dup[:3]}); 커널 출력 폴더를 확인하라")
    extra = sorted(set(seen) - expect)
    if extra:
        ap.error(f"커널 출력에 --n-tasks {len(task_ids)} 의 기대 목록 밖 과제 {len(extra)}개가 있다(예 {extra[:3]}); 기대 과제 수 {len(task_ids)}, 받은 과제 수 {len(seen)}; --n-tasks 를 확인하라")
    if n_with == len(kernels) and set(seen) != expect:      # 모든 커널에 summary 가 있을 때만 합집합 전체를 비교(summary 없는 커널의 몫은 빠질 수 있다)
        miss = sorted(expect - set(seen))
        ap.error(f"커널 출력의 과제 합집합이 --n-tasks {len(task_ids)} 의 기대 목록과 다르다: 기대 과제 수 {len(task_ids)}, 받은 과제 수 {len(seen)}, 빠진 과제 {len(miss)}개(예 {miss[:3]}); --n-tasks 를 확인하라")


def manipulation(kern):
    """커널 하나의 조작 확인 -> {ok, reasons}. 어댑터 적재 + 출력 다름 2/2 + 번들 sha 둘 + 조기 중단 없음."""
    s, why = kern["summary"], []
    if not s:
        return {"ok": False, "reasons": ["v4sub_kernel_summary.json 없음"]}
    mc = s.get("manipulation_check") or {}
    if not mc:
        why.append("조작 확인 기록 없음(v78 서버가 뜨기 전에 멈춤)")
    else:
        if not mc.get("adapter_loaded"):
            why.append(f"어댑터 id 가 served ids 에 없음 {mc.get('served_model_ids')}")
        if mc.get("n_outputs_differ") != 2 or mc.get("n_prompts") != 2:
            why.append(f"출력 다름 {mc.get('outputs_differ')} (2/2 필요)")
    sha = s.get("bundle_sha256") or {}
    if sha.get("base") != BASE_SHA:
        why.append(f"v10 번들 sha {sha.get('base')} != {BASE_SHA[:8]}")
    if sha.get("v78") != V78_SHA:
        why.append(f"v78 zip sha {sha.get('v78')} != {V78_SHA[:8]}")
    if s.get("stop_why"):
        why.append(f"커널이 중간에 멈춤: {s['stop_why']}")
    return {"ok": not why, "reasons": why}


def manipulation_candidate(kern, key):
    """후보 단독 팔 커널 하나의 확인 -> {ok, reasons}. 음성 확인: served ids 에 어댑터 없음 + 번들 sha 일치 + 조기 중단 없음. (어댑터 조작 확인은 없다: LoRA 가 없다.)"""
    s, why = kern["summary"], []
    if not s:
        return {"ok": False, "reasons": ["v4one_kernel_summary.json 없음"]}
    mc = s.get("served_ids_check") or {}
    if not mc:
        why.append("served ids 확인 기록 없음(서버가 뜨기 전에 멈춤)")
    elif not mc.get("adapter_free"):
        why.append(f"served ids 에 어댑터가 있거나 읽지 못함 {mc.get('served_model_ids')} {mc.get('error', '')}".strip())
    want = CANDIDATES[key]["sha"]
    got = (s.get("bundle_sha256") or {}).get(key)
    if got != want:
        why.append(f"{CANDIDATES[key]['cand']} 번들 sha {got} != {want[:8]}")
    if s.get("candidate") != CANDIDATES[key]["cand"] or s.get("arm") != key:
        why.append(f"커널 후보 {s.get('candidate')}/{s.get('arm')} != {CANDIDATES[key]['cand']}/{key}")
    if s.get("stop_why"):
        why.append(f"커널이 중간에 멈춤: {s['stop_why']}")
    return {"ok": not why, "reasons": why}


def manipulation_base_record(kern):
    """v10 기록 커널(v4full_v78 출력) 하나: v10 번들 sha 만 본다(그 커널의 v78 팔 조작 확인은 이 판정과 무관)."""
    s = kern["summary"]
    if not s:
        return {"ok": False, "reasons": ["v10 기록 커널 summary 없음"]}
    got = (s.get("bundle_sha256") or {}).get("base")
    return {"ok": got == BASE_SHA, "reasons": [] if got == BASE_SHA else [f"v10 번들 sha {got} != {BASE_SHA[:8]}"]}


def manipulation_ab(kern, key):
    """같은 커널 A/B(v4ab12) 커널 하나의 확인 -> {ok, reasons}. 음성 확인: 두 팔 모두 served ids 에 어댑터 없음 + 두 번들 sha 일치 + 후보 이름 일치 + 조기 중단 없음. (LoRA 가 없어 어댑터 조작 확인은 없다.)"""
    s, why = kern["summary"], []
    if not s:
        return {"ok": False, "reasons": ["v4ab12_kernel_summary.json 없음"]}
    chk = s.get("served_ids_check") or {}
    for arm in ("base", key):
        c = chk.get(arm)
        if not c:
            why.append(f"{arm} 팔 served ids 확인 기록 없음(그 팔의 서버가 뜨기 전에 멈춤)")
        elif not c.get("adapter_free"):
            why.append(f"{arm} 팔 served ids 에 어댑터가 있거나 읽지 못함 {c.get('served_model_ids')} {c.get('error', '')}".strip())
    sha = s.get("bundle_sha256") or {}
    if sha.get("base") != BASE_SHA:
        why.append(f"v10 번들 sha {sha.get('base')} != {BASE_SHA[:8]}")
    want = CANDIDATES[key]["sha"]
    if sha.get(key) != want:
        why.append(f"{CANDIDATES[key]['cand']} 번들 sha {sha.get(key)} != {want[:8]}")
    if s.get("candidate") != CANDIDATES[key]["cand"] or s.get("cand_key") != key:
        why.append(f"커널 후보 {s.get('candidate')}/{s.get('cand_key')} != {CANDIDATES[key]['cand']}/{key}")
    if s.get("stop_why"):
        why.append(f"커널이 중간에 멈춤: {s['stop_why']}")
    return {"ok": not why, "reasons": why}


def collect_ab(kernels, task_ids, key):
    """같은 커널 A/B: 후보 팔 기록(bundle == key)은 두 번째 팔 자리 'v78' 로 모은다(내부 이름). 원래 팔 이름은 _src_bundle 에 남긴다(패치·trace 폴더 이름). -> {arm: [records]}"""
    mapped = [dict(k, records=[dict(r, bundle="v78", _src_bundle=key) if r.get("bundle") == key else dict(r, _src_bundle=r.get("bundle")) for r in k["records"]]) for k in kernels]
    return collect(mapped, task_ids)


def gen_speed_ref(records):
    """참고값(판정 무관): 팔별 생성 속도 = 과제별 (trace 의 metrics.completion_tokens 합) ÷ agent_wall_s 의 중앙값(status=done 이고 trace 가 있는 과제만),
    과제당 평균 에이전트 시간(status=done 전체), 두 팔의 비(후보/v10). records = collect_ab 결과. trace = <커널 폴더>/harness/<팔>/traces/trace_<과제>.json"""
    out = {}
    for arm in ARMS:
        rates, walls, no_trace = [], [], 0
        for r in records[arm]:
            if r.get("status") != "done" or not r.get("agent_wall_s"):
                continue
            walls.append(r["agent_wall_s"])
            tp = os.path.join(r.get("_kernel_dir") or "", "harness", r.get("_src_bundle") or arm, "traces", f"trace_{r['instance_id']}.json")
            if not os.path.exists(tp):
                no_trace += 1
                continue
            steps = json.load(open(tp, encoding="utf-8")).get("steps", [])
            ct = sum(((s.get("metrics") or {}).get("completion_tokens") or 0) for s in steps)
            if ct > 0:
                rates.append(ct / r["agent_wall_s"])
        out[arm] = {"n_done": len(walls), "n_rate": len(rates), "n_no_trace": no_trace, "median_tok_per_s": statistics.median(rates) if rates else None,
                    "mean_agent_s": statistics.mean(walls) if walls else None}
    b, c = out["base"], out["v78"]
    out["speed_ratio"] = (c["median_tok_per_s"] / b["median_tok_per_s"]) if (b["median_tok_per_s"] and c["median_tok_per_s"]) else None
    out["agent_time_ratio"] = (c["mean_agent_s"] / b["mean_agent_s"]) if (b["mean_agent_s"] and c["mean_agent_s"]) else None
    return out


def collect_candidate(cand_kernels, base_kernels, task_ids, key):
    """후보 커널의 기록(bundle == key)은 두 번째 팔 자리 'v78' 로, v10 기록 커널의 base 기록은 'base' 로 모은다. -> {arm: [records]}"""
    mapped = [dict(k, records=[dict(r, bundle="v78") for r in k["records"] if r.get("bundle") == key]) for k in cand_kernels]
    only_base = [dict(k, records=[r for r in k["records"] if r.get("bundle") == "base"]) for k in base_kernels]
    return {"base": collect(only_base, task_ids)["base"], "v78": collect(mapped, task_ids)["v78"]}


def collect(kernels, task_ids):
    """커널들의 팔별 기록 -> {arm: [records]} (task_ids 안의 과제만, 같은 (팔, 과제)가 둘이면 마지막)."""
    out = {a: {} for a in ARMS}
    for k in kernels:
        for r in k["records"]:
            if r.get("bundle") in out and r.get("instance_id") in set(task_ids):
                out[r["bundle"]][r["instance_id"]] = dict(r, _kernel_dir=k["dir"])
    return {a: [out[a][t] for t in task_ids if t in out[a]] for a in ARMS}


def grade_dirs(kernels, out_root, labels=None):
    """--run-grade: 팔별로 두 커널의 패치를 한 폴더로 모은다(파일 복사만). labels = {내부 팔 이름: 커널 출력의 팔 폴더 이름} (같은 커널 A/B 에서 v78 -> v12). -> {arm: dir}"""
    res = {}
    for a in ARMS:
        lab_ = (labels or {}).get(a, a)
        d = os.path.join(out_root, f"patches_{lab_}")
        os.makedirs(d, exist_ok=True)
        for k in kernels:
            for p in glob.glob(os.path.join(k["dir"], "harness", lab_, "patches", "*.patch")):
                shutil.copy2(p, os.path.join(d, os.path.basename(p)))
        res[a] = d
    return res


def analyze(task_ids, records, grades, grade_logs=None, kernel_manip=None, kernels=None, max_harness_errors=None):
    """순수 함수. records {arm: [rec]}, grades {arm: {iid: row}}, grade_logs {arm: {iid: text}}, kernel_manip [{ok, reasons}] (커널마다).
    -> dict(per_arm(V.summarize 결과), pairs, judge, time, extras)."""
    grade_logs = grade_logs or {a: {} for a in ARMS}
    per_arm = {a: V.summarize(task_ids, records[a], grades[a], None, None, grade_logs.get(a, {})) for a in ARMS}
    cls = {a: {t: per_arm[a]["per_task"][t]["class"] for t in task_ids} for a in ARMS}
    recmap = {a: {r["instance_id"]: r for r in records[a]} for a in ARMS}
    incomplete = {"skipped_time_guard": 0, "cut_by_time_guard": 0, "기록 없음": 0, "채점 불가": 0}
    pairs, drop = {}, {}
    for t in task_ids:
        why = None
        for a in ARMS:
            r = recmap[a].get(t)
            if r is None:
                why = why or "기록 없음"
            elif r.get("status") == "skipped_time_guard":
                why = why or "skipped_time_guard"
            elif r.get("status") == "cut_by_time_guard":
                why = why or "cut_by_time_guard"
            elif cls[a][t] in (V.NOT_RUN, V.NO_GRADE):
                why = why or "채점 불가"
        if why:
            incomplete[why] += 1
            drop[t] = why
        else:
            pairs[t] = (per_arm["base"]["per_task"][t]["resolved"], per_arm["v78"]["per_task"][t]["resolved"])
    w, l, both, neither = pair_outcomes(pairs)
    manip = kernel_manip or []
    manip_ok = bool(manip) and all(m["ok"] for m in manip)
    # 하네스 오류(후보 단독 팔 모드 판정에만 쓴다): 두 팔 합계 = 하네스 예외(status=exception) + 채점기 harness_error(NO_GRADE, 건너뛴 과제는 제외)
    herr = {a: sum(1 for r in records[a] if r.get("status") == "exception") + sum(1 for t in task_ids if cls[a][t] == V.NO_GRADE and recmap[a].get(t) is not None
                                                                                       and recmap[a][t].get("status") not in ("skipped_time_guard", "cut_by_time_guard", "exception")) for a in ARMS}
    verdict = judge(len(pairs), w, l, manip_ok, n_total=len(task_ids), harness_errors=sum(herr.values()), max_harness_errors=max_harness_errors)
    verdict["harness_errors"] = herr
    by_repo = {}
    for t, (b, v) in pairs.items():
        rp = V.repo_short(t)
        x = by_repo.setdefault(rp, {"pairs": 0, "base": 0, "v78": 0, "w": 0, "l": 0})
        x["pairs"] += 1
        x["base"] += b
        x["v78"] += v
        x["w"] += v and not b
        x["l"] += b and not v
    # 짝별 에이전트 시간 비율 (v78 / v10), status=done 인 짝만
    ratios, ba, va = [], [], []
    for t in pairs:
        rb, rv = recmap["base"][t], recmap["v78"][t]
        if rb.get("status") == "done" and rv.get("status") == "done" and rb.get("agent_wall_s") and rv.get("agent_wall_s") is not None:
            ratios.append(rv["agent_wall_s"] / rb["agent_wall_s"])
            ba.append(rb["agent_wall_s"])
            va.append(rv["agent_wall_s"])
    tm = {"n": len(ratios), "mean_of_ratios": statistics.mean(ratios) if ratios else None, "median_of_ratios": statistics.median(ratios) if ratios else None,
          "ratio_of_means": (statistics.mean(va) / statistics.mean(ba)) if ba else None}
    tm["warn_over_1.15"] = bool(tm["mean_of_ratios"] is not None and tm["mean_of_ratios"] > TIME_RATIO_WARN)
    extras = {}
    for a in ARMS:
        rs = records[a]
        extras[a] = {"n_records": len(rs), "empty_patch_done": sum(1 for r in rs if r.get("status") == "done" and not r.get("agent_patch_chars")),
                     "harness_errors_exception": sum(1 for r in rs if r.get("status") == "exception"),
                     "tool_cap_hit": sum(1 for r in rs if r.get("budget_hit") == "tool"), "time_cap_hit": sum(1 for r in rs if r.get("budget_hit") == "time"),
                     "cut_by_task_wall_cap": sum(1 for r in rs if r.get("status") == "cut_by_task_wall_cap"),
                     "skipped_time_guard": sum(1 for r in rs if r.get("status") == "skipped_time_guard")}
    quota = None
    if kernels:
        el = [(k["summary"] or {}).get("total_elapsed_s") for k in kernels]
        if all(e is not None for e in el):
            quota = {"kernel_elapsed_s": el, "quota_h_estimate": round(2 * sum(el) / 3600, 2)}
    return {"n_tasks": len(task_ids), "per_arm": per_arm, "classes": cls, "pairs": {"n": len(pairs), "w": w, "l": l, "both": both, "neither": neither, "dropped": drop, "dropped_by_reason": incomplete,
                                                                                    "by_repo": by_repo, "per_task": {t: {"base": b, "v78": v} for t, (b, v) in pairs.items()}},
            "judge": verdict, "time": tm, "extras": extras, "manipulation": manip, "quota": quota}


# ----------------------------------------------------------------------------------------------- 출력
DECISION_TEXT_V78 = "결정: PASS → v12 자리 교체를 사용자와 상의; HARM → v78 을 최종 2개 후보에서 뺌; 그 외 → 결정 불변, LB 규칙"
DECISION_TEXT_CAND = ("결정(후보 단독 팔, 카드 t_83f4519f; 최종 선택은 사용자): v69 또는 v46 이 PASS → v12 자리를 그 제출 id 로 바꿀지 상의(final_pick_check.py 로 다시 계산); "
                      "v12 가 HARM → v12 자리를 v69 r1 또는 v9 로 바꿀지 상의; 그 밖 → v10 + v12 유지")
DECISION_TEXT_AB = ("결정(같은 커널 A/B, 카드 t_149d4ef8; 최종 선택은 사용자): v12 가 HARM → 최종 2번째 자리(v12 57138844)를 바꿀지 사용자와 상의(대안 후보는 그때 근거를 다시 계산); "
                    "그 밖(PASS·차이 없음·미검증) → v10 + v12 유지")
def render(a, grade_paths=None, kernels=None, task_ids=None):
    L_ = []
    p = L_.append
    j, pr = a["judge"], a["pairs"]
    full = a["n_tasks"] == 108
    CL = CAND["label"]
    lab = lambda arm: arm if not (CAND["mode"] or AB["mode"]) else ("v10" if arm == "base" else CL)  # noqa: E731  (기본 모드는 기존 출력 그대로: 팔 이름 base / v78)
    p(f"# {CL} 대 v10 — V4 {'108과제 전부' if full else '앞 ' + str(a['n_tasks']) + '과제 부분집합'} {'후보 단독 팔 (v10 쪽은 v4full_v78 의 기존 기록과 과제별 짝)' if CAND['mode'] else ('같은 커널 A/B (한 커널 쌍이 두 팔을 번갈아 실행)' if AB['mode'] else 'A/B')} (표기: V4 n={pr['n']} 완료된 짝 / {a['n_tasks']}과제" + ("" if full else "; V4 부분집합 판정이며 정식 AGENTS §1-4 판정이 아님") + ")")
    p("\n## 조작 확인 (커널별)")
    for i, m in enumerate(a["manipulation"]):
        p(f"  - 커널 {i + 1}: {'OK' if m['ok'] else 'FAIL'}" + ("" if m["ok"] else " — " + "; ".join(m["reasons"])))
    if not a["manipulation"]:
        p("  - 커널 출력 없음")
    p("\n## 팔별 해결 수 (과제 전체 기준, 미실행·채점 불가는 미해결로 세되 아래에 따로 표시)")
    for arm in ARMS:
        s = a["per_arm"][arm]
        p(f"  - {lab(arm)}: {s['resolved']}/{s['n']}  (" + ", ".join(f"{rp} {v['resolved']}/{v['n']}" for rp, v in s["by_repo"].items()) + ")")
    p(f"\n## 완료된 짝: {pr['n']}  (제외 {a['n_tasks'] - pr['n']}: {pr['dropped_by_reason']})")
    for rp, x in sorted(pr["by_repo"].items()):
        p(f"  - {rp}: 짝 {x['pairs']}, v10 {x['base']}, {CL} {x['v78']}, W {x['w']}, L {x['l']}")
    p(f"  W({CL}만 해결) {pr['w']} / L(v10만 해결) {pr['l']} / 둘 다 {pr['both']} / 둘 다 못 품 {pr['neither']}")
    base_n = sum(v["base"] for v in pr["per_task"].values())
    v78_n = sum(v["v78"] for v in pr["per_task"].values())
    p(f"  완료된 짝 기준 해결: v10 {base_n}, {CL} {v78_n}, Δ({CL}−v10) = {j['delta']:+d}")
    p(f"  단측 정확 부호검정 p = {j['p']:.6f}  (W={pr['w']}, L={pr['l']})")
    p(f"\n## 판정: **{j['verdict']}** — {j['reason']}")
    p(f"  (PASS: 짝 ≥ {j['min_pairs']}(과제의 75%), Δ ≥ +3, 단측 p < 0.10, 조작 확인 OK / HARM: L−W ≥ 3 이고 v10 쪽 단측 p < 0.10 (대칭) / 그 사이: 차이 없음 = 검출 한계 밖, 미검증 / 짝 < {j['min_pairs']} 또는 조작 확인 실패: 미검증. {DECISION_TEXT_CAND if CAND['mode'] else (DECISION_TEXT_AB if AB['mode'] else DECISION_TEXT_V78)})")
    if CAND["mode"] or AB["mode"]:
        p(f"  하네스 오류(두 팔 합계, ≥ {HARNESS_ERR_LIMIT} 이면 미검증): v10 {j['harness_errors']['base']}, {CL} {j['harness_errors']['v78']}, 합계 {sum(j['harness_errors'].values())}")
    p(f"  v10 쪽 단측 p(L={pr['l']}, W={pr['w']}) = {j['p_harm']:.6f}")
    p("\n## 실패 분류 (AGENTS §4) — 두 팔 나란히")
    p(f"| 분류 | v10 | {CL} |\n|---|---|---|")
    for c in list(V.CLASSES) + [V.NOT_RUN, V.NO_GRADE]:
        p(f"| {c} | {a['per_arm']['base']['class_counts'][c]} | {a['per_arm']['v78']['class_counts'][c]} |")
    p(f"| (참고) 하네스 예외 status=exception | {a['per_arm']['base']['harness_exceptions']} | {a['per_arm']['v78']['harness_exceptions']} |")
    p("\n과제별 (해결하지 못한 과제만; 로그 경로 포함)")
    p("| 팔 | 과제 | 저장소 | 분류 | status | budget_hit | agent_s | 커널 로그 | 채점 로그 |\n|---|---|---|---|---|---|---|---|---|")
    for arm in ARMS:
        for t, v in a["per_arm"][arm]["per_task"].items():
            if v["class"] is None:
                continue
            klog = f"harness/{CAND['key'] if ((CAND['mode'] or AB['mode']) and arm == 'v78') else arm}/logs/{t}.log"
            glog = (os.path.splitext(grade_paths[arm])[0] + f".logs/{t}.log") if grade_paths else "-"
            p(f"| {lab(arm)} | {t} | {v['repo']} | {v['class']} | {v['status']} | {v['budget_hit']} | {v['agent_wall_s']} | <커널 출력>/{klog} | {glog} |")
    p("\n## 보고 항목 (판정 무관)")
    tm = a["time"]
    if tm["n"]:
        p(f"  짝별 에이전트 시간 비율({CL}/v10, status=done 인 짝 {tm['n']}): 평균 {tm['mean_of_ratios']:.3f}, 중앙 {tm['median_of_ratios']:.3f}, 평균의 비 {tm['ratio_of_means']:.3f}"
          + (f"  ※ 1.15 초과: {'후보를 다시 돌리기 전에' if (CAND['mode'] or AB['mode']) else 'v78 2회차를 내기 전에'} 12h 위험을 다시 계산한다" if tm["warn_over_1.15"] else ""))
    else:
        p("  짝별 에이전트 시간 비율: 계산 가능한 짝 없음")
    for arm in ARMS:
        e = a["extras"][arm]
        p(f"  {lab(arm)}: 빈 패치(done) {e['empty_patch_done']}, 하네스 오류(exception) {e['harness_errors_exception']}, 도구 상한 도달 {e['tool_cap_hit']}, 시간 상한 도달 {e['time_cap_hit']}, 과제 {CANDIDATES[CAND['key']]['task_cap'] if (CAND['mode'] and arm == 'v78') else 13}분 상한 컷 {e['cut_by_task_wall_cap']}, 미실행(skipped_time_guard) {e['skipped_time_guard']}")
    if a["quota"]:
        p(f"  쿼터 추정 = 2 × 커널 경과시간 합 = {a['quota']['quota_h_estimate']} h  (추정, 화면 값이 아님; 커널 경과 s {a['quota']['kernel_elapsed_s']})")
    ref = a.get("ab_ref")
    if ref:                                                  # 같은 커널 A/B 모드만(판정에는 쓰지 않는다)
        f2 = lambda x, nd=2: "-" if x is None else f"{x:.{nd}f}"  # noqa: E731
        b_, c_ = ref["base"], ref["v78"]
        p(f"  [참고·판정 무관] 팔별 생성 속도(과제별 trace completion_tokens 합 ÷ 에이전트 시간(agent_wall_s, 도구 실행 시간 포함), status=done, 중앙값; 완성 토큰/초): "
          f"v10 {f2(b_['median_tok_per_s'])} (과제 {b_['n_rate']}, trace 없음 {b_['n_no_trace']}), {CL} {f2(c_['median_tok_per_s'])} (과제 {c_['n_rate']}, trace 없음 {c_['n_no_trace']}), 비({CL}/v10) {f2(ref['speed_ratio'], 3)}")
        p(f"  [참고·판정 무관] 과제당 평균 에이전트 시간(status=done 전체 기록): v10 {f2(b_['mean_agent_s'], 1)} s (n={b_['n_done']}), {CL} {f2(c_['mean_agent_s'], 1)} s (n={c_['n_done']}), "
          f"비({CL}/v10) {f2(ref['agent_time_ratio'], 3)}  (AGENTS §1-6 런타임 관문 ≤ 1.10; 같은 커널 두 팔의 비라 관문 조건과 같은 GPU 실행)")
    return "\n".join(L_)


def render_appendix(noise, rows, ok, grade_time=None, n=N_TASKS_DEFAULT):
    L_ = []
    p = L_.append
    p("\n## 부록 A. 잡음 대조군 재계산 (새 GPU 없음)")
    p(f"  과거 v10 V4 채점 파일 {noise['n_runs']}개(실행 1회씩), 과제 {noise['n_tasks']}개, 같은 과제끼리 모든 짝: {noise['n_pairs']}쌍 중 갈림 {noise['n_disagree']}쌍 ({noise['disagree_rate'] * 100:.1f}%)")
    p(f"  해결률: 전체 실행 {noise['resolved_rate_all_runs']:.3f} (카드 {NOISE_RATE_CARD}), 짝 가중 {noise['resolved_rate_pair_weighted']:.3f}")
    p(f"  카드 값 {NOISE_PAIRS_CARD}쌍 중 {NOISE_DISAGREE_CARD}쌍(4.9%)과 같음: {noise['n_pairs'] == NOISE_PAIRS_CARD and noise['n_disagree'] == NOISE_DISAGREE_CARD}")
    p(f"\n## 부록 B. 검정력 표 재현 (n={n} 짝, 대칭 HARM 규칙, 잡음 모형: 과제마다 P(W)=q/2+max(e,0), P(L)=q/2+max(−e,0), q=갈림 비율; e=새로 푼 과제 비율)")
    p(f"| 효과 e | PASS 정확 | PASS 모의{MC_REPS} | PASS 카드 | 차이(정확−카드) | HARM 정확 | HARM 모의{MC_REPS} | HARM 카드 | 차이 |\n|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        f = lambda x: "-" if x is None else f"{x:.3f}"  # noqa: E731
        p(f"| {r['effect'] * 100:+.2f}pp | {r['exact']['PASS']:.3f} | {r['mc']['PASS']:.3f} | {f(r['card_pass'])} | {f(r['pass_diff_exact'])} | {r['exact']['HARM']:.3f} | {r['mc']['HARM']:.3f} | {f(r['card_harm'])} | {f(r['harm_diff_exact'])} |")
    state = "카드 값 없음(이 n 은 비교 대상 없음)" if ok is None else ("재현됨" if ok else "재현 안 됨 — 구현이 틀린 것이니 멈추고 보고한다")
    p(f"  재현 판정(PASS 0 / +1.45 / +4.7pp 와 HARM −3pp / 0 이 카드값 ± {POWER_TOL} 안): {state}")
    if grade_time:
        p(f"\n## 부록 C. 로컬 채점 시간 추정 [추정]\n  {grade_time}")
    return "\n".join(L_)


def grade_time_estimate(files=None, n_patches=128, concurrency=4):
    rows = []
    for f in (files if files is not None else V.default_history_files()):
        rows += [r for r in V.load_grades(f).values() if r.get("duration_seconds")]
    if not rows:
        return None
    d = sorted(r["duration_seconds"] for r in rows)
    mean = statistics.mean(d)
    return (f"기존 채점 {len(d)}건의 패치당 duration_seconds 평균 {mean:.1f}s, 중앙 {statistics.median(d):.1f}s, 최대 {d[-1]:.1f}s → {n_patches}패치 ÷ 동시 {concurrency} × 평균 ≈ "
            f"{n_patches * mean / concurrency / 60:.1f}분 (이미지 준비·환경 구성 시간 제외; {n_patches}패치 채점은 실측한 적 없음)")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--k1", help="커널 출력 폴더 1 (--kernels 와 합쳐서 쓴다)")
    ap.add_argument("--k2", help="커널 출력 폴더 2")
    ap.add_argument("--kernels", nargs="+", default=[], help="커널 출력 폴더들(--k1/--k2 에 더해). 개수는 --n-kernels 와 같아야 한다")
    ap.add_argument("--n-kernels", type=int, default=2, help="커널 개수(기본 2: 64과제 2×32, 108과제 2×54)")
    ap.add_argument("--n-tasks", type=int, default=N_TASKS_DEFAULT, help="과제 수 = src/v4full_pick.py 순서의 앞 N개(64 또는 108; 기본 64)")
    ap.add_argument("--grade-base", default=None, help="기본 results/<v4sub_v78|v4full_v78>/v4_grade_base.jsonl")
    ap.add_argument("--grade-v78", default=None)
    ap.add_argument("--run-grade", action="store_true", help="팔별 패치를 모아 로컬 V4 채점기를 먼저 실행(Docker 필요, 이어하기 지원)")
    ap.add_argument("--candidate", choices=sorted(CANDIDATES), default=None, help="후보 단독 팔 모드: v69 | v46 | v12 (--k1/--k2 = kernels/v4one_<후보>_k1/k2 의 출력; v10 쪽은 --base-kernels 의 기존 기록과 짝)")
    ap.add_argument("--base-kernels", nargs="+", default=None, help="후보 단독 팔 모드: v10 기록 커널 출력 폴더들(기본 data/v4full_v78_gpu/k1 data/v4full_v78_gpu/k2)")
    ap.add_argument("--grade-cand", default=None, help="후보 단독 팔 모드: 후보 채점 jsonl(기본 results/v4one_<후보>/v4_grade_<후보>.jsonl). 같은 커널 A/B 모드: 후보 팔 채점 jsonl(기본 results/v4ab12/v4_grade_<후보>.jsonl)")
    ap.add_argument("--ab-arm", choices=sorted(CANDIDATES), default=None, help="같은 커널 A/B 모드(카드 t_149d4ef8): 후보 팔 이름 v12 (--k1/--k2 = kernels/v4ab12_k1/k2 의 출력; 두 팔 base=v10 과 후보가 한 커널 쌍에서 나온다; 결과 폴더 results/v4ab12)")
    ap.add_argument("--power-only", action="store_true")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    CAND.update(mode=False, label="v78", key=None)         # 모듈 전역이므로 main() 을 같은 프로세스에서 다시 부를 때 앞 호출의 후보 모드가 남지 않게 매번 초기화한다
    AB.update(mode=False)
    n = a.n_tasks
    gb_user = a.grade_base
    rdir = os.path.join(ROOT, "results", "v4full_v78" if n == 108 else "v4sub_v78")
    a.grade_base = a.grade_base or os.path.join(rdir, "v4_grade_base.jsonl")
    a.grade_v78 = a.grade_v78 or os.path.join(rdir, "v4_grade_v78.jsonl")
    if a.ab_arm:
        if a.candidate:
            ap.error("--ab-arm 과 --candidate 는 같이 쓰지 않는다")
        if n != 108:
            ap.error("--ab-arm 은 108과제 전부(--n-tasks 108)에서만 쓴다")
        AB.update(mode=True)
        CAND.update(label=a.ab_arm, key=a.ab_arm)
        ab_dir = os.path.join(ROOT, "results", "v4ab12")
        a.grade_base = gb_user or os.path.join(ab_dir, "v4_grade_base.jsonl")
        a.grade_v78 = a.grade_cand or os.path.join(ab_dir, f"v4_grade_{a.ab_arm}.jsonl")
    if a.candidate:
        if n != 108:
            ap.error("--candidate 는 108과제 전부(--n-tasks 108)에서만 쓴다")
        CAND.update(mode=True, label=a.candidate, key=a.candidate)
        a.grade_v78 = a.grade_cand or os.path.join(ROOT, "results", f"v4one_{a.candidate}", f"v4_grade_{a.candidate}.jsonl")
        base_dirs = a.base_kernels or [os.path.join(ROOT, "data", "v4full_v78_gpu", "k1"), os.path.join(ROOT, "data", "v4full_v78_gpu", "k2")]
    runs = history_runs()
    noise = noise_control(runs)
    rows, power_ok = power_table(noise["disagree_rate"], n)
    out_txt = ""
    res = {"noise": noise, "power_rows": rows, "power_reproduced": power_ok, "n_tasks": n}
    if not a.power_only:
        kdirs = [d for d in (a.k1, a.k2) if d] + list(a.kernels)
        if len(kdirs) != a.n_kernels:
            ap.error(f"커널 출력 폴더 {a.n_kernels}개가 필요하다(받은 것 {len(kdirs)}개); --power-only 면 필요 없다")
        sys.path.insert(0, os.path.join(ROOT, "src"))
        from v4full_pick import order  # noqa: E402
        task_ids = order()[:n]
        assert len(task_ids) == n, f"v4full_pick 순서에는 {len(task_ids)}과제뿐"
        kernels = [read_kernel(d) for d in kdirs]
        check_task_lists(kernels, task_ids, ap)          # --n-tasks 와 커널의 과제 목록이 다르면 종료 코드 2 (카드 t_035b2bec)
        paths = {"base": a.grade_base, "v78": a.grade_v78}
        base_kernels = [read_kernel(d) for d in base_dirs] if a.candidate else []
        if a.ab_arm:
            for k in kernels:                                    # 커널 요약의 후보는 --ab-arm 의 것이어야 한다(다른 커널 출력을 섞어 넣는 사고 방지)
                if k["summary"] and k["summary"].get("candidate") != CANDIDATES[a.ab_arm]["cand"]:
                    ap.error(f"커널 출력의 후보 {k['summary'].get('candidate')} 가 --ab-arm {a.ab_arm}({CANDIDATES[a.ab_arm]['cand']}) 와 다르다")
        if a.candidate:
            check_task_lists(base_kernels, task_ids, ap)
            for k in kernels:                                    # 후보 커널의 요약은 자기 후보의 것이어야 한다(다른 후보 출력을 섞어 넣는 사고 방지)
                if k["summary"] and k["summary"].get("candidate") != CANDIDATES[a.candidate]["cand"]:
                    ap.error(f"커널 출력의 후보 {k['summary'].get('candidate')} 가 --candidate {a.candidate}({CANDIDATES[a.candidate]['cand']}) 와 다르다")
        if a.run_grade and a.candidate:                          # 후보 패치만 채점한다(v10 기존 채점은 그대로 둔다)
            root_ = os.path.dirname(a.grade_v78)
            d_ = os.path.join(root_, f"patches_{a.candidate}")
            os.makedirs(d_, exist_ok=True)
            for k in kernels:
                for pth in glob.glob(os.path.join(k["dir"], "harness", a.candidate, "patches", "*.patch")):
                    shutil.copy2(pth, os.path.join(d_, os.path.basename(pth)))
            cmd = [os.path.join(ROOT, ".venv", "bin", "python"), os.path.join(ROOT, "src", "grade_patches_v3.py"), "--patches-dir", d_, "--out", a.grade_v78, "--v4-envs", "configs/valset_v4_envs.json"]
            print("RUN", " ".join(cmd), flush=True)
            rc = subprocess.run(cmd, cwd=ROOT).returncode
            if rc != 0:
                print("grader exit", rc)
                return rc
        elif a.run_grade:
            root_ = os.path.dirname(a.grade_base)
            os.makedirs(root_, exist_ok=True)
            dirs = grade_dirs(kernels, root_, {"v78": a.ab_arm} if a.ab_arm else None)
            py = os.path.join(ROOT, ".venv", "bin", "python")
            for arm in ARMS:
                cmd = [py, os.path.join(ROOT, "src", "grade_patches_v3.py"), "--patches-dir", dirs[arm], "--out", paths[arm], "--v4-envs", "configs/valset_v4_envs.json"]
                print("RUN", " ".join(cmd), flush=True)
                rc = subprocess.run(cmd, cwd=ROOT).returncode
                if rc != 0:
                    print("grader exit", rc)
                    return rc
        grades = {arm: V.load_grades(paths[arm]) for arm in ARMS}
        logs = {arm: {} for arm in ARMS}
        for arm in ARMS:
            logdir = os.path.splitext(paths[arm])[0] + ".logs"
            for t in task_ids:
                lp = os.path.join(logdir, f"{t}.log")
                if os.path.exists(lp):
                    logs[arm][t] = open(lp, encoding="utf-8", errors="replace").read()
        if a.candidate:
            records = collect_candidate(kernels, base_kernels, task_ids, a.candidate)
            manips = [manipulation_candidate(k, a.candidate) for k in kernels] + [manipulation_base_record(k) for k in base_kernels]
            an = analyze(task_ids, records, grades, logs, manips, kernels, max_harness_errors=HARNESS_ERR_LIMIT)
        elif a.ab_arm:                                           # 같은 커널 A/B: 두 팔이 같은 커널 쌍에서 나온다. 하네스 오류(두 팔 합계) ≥ 10 이면 미검증(카드 t_149d4ef8)
            records = collect_ab(kernels, task_ids, a.ab_arm)
            an = analyze(task_ids, records, grades, logs, [manipulation_ab(k, a.ab_arm) for k in kernels], kernels, max_harness_errors=HARNESS_ERR_LIMIT)
            an["ab_ref"] = gen_speed_ref(records)
        else:
            records = collect(kernels, task_ids)
            an = analyze(task_ids, records, grades, logs, [manipulation(k) for k in kernels], kernels)
        out_txt = render(an, paths, kernels, task_ids)
        res["analysis"] = an
    out_txt += "\n" + render_appendix(noise, rows, power_ok, grade_time_estimate(n_patches=2 * n), n)
    print(out_txt)
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    return 0 if power_ok in (True, None) else 3


if __name__ == "__main__":
    sys.exit(main())
