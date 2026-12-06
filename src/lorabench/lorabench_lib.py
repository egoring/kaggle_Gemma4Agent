"""lorabench_lib.py : G-1 어댑터 속도 측정의 순수 로직 (kanban t_3042a301). 표준 라이브러리만.

커널(src/make_lorabench_kernel.py)이 이 파일을 그대로 내장하고, 판정 스크립트(analysis/lorabench_summary.py)와 생성기가 같이 쓴다.

== 트레이스 시간 분해 (f 의 정의, 사전 등록) ==
abv2 v10_temp10 트레이스(ATIF)의 각 step 에는 extra.elapsed_s (이벤트 시각, 에이전트 시작 기준 초)가 있다. 이벤트 순서대로
  prev_end = 직전 이벤트의 끝 시각 (step 에 observation 이 있으면 observation.extra.elapsed_s, 없으면 step 의 elapsed_s)
  LLM 구간(step) = metrics.completion_tokens 가 있는 agent step 의 (elapsed_s - prev_end)  (음수는 0)
  trace_total   = 트레이스에서 가장 큰 elapsed_s (observation 포함)
f = Σ_{34 트레이스} Σ LLM 구간 / Σ_{34 트레이스} trace_total   (합산 비율. 트레이스별 비율의 평균이 아니다)
즉 "에이전트 시간 중 LLM 호출이 차지한 비율"이다. 도구 실행·하네스 오버헤드·검증은 LLM 이 아니다. 컨텍스트 압축 요약 호출은 다음 agent step 의
앞 구간에 섞여 LLM 구간으로 센다(별도 step 이 없다). 시간 상한에서 잘린 트레이스의 마지막 미완료 호출은 센다 쪽에도 총합 쪽에도 없다(과소 계상).
참고값 f_task 는 분모를 records 의 task_wall_s(셋업·검증 포함)로 바꾼 것이며 결정에는 쓰지 않는다.
"""
import hashlib
import json
import math

ADAPTER_ARMS = ("A1", "A2")
TOL = 0.02                 # 서버 렌더 토큰 수 vs 트레이스 prompt_tokens 허용 오차(build_sites.py 와 같음)
MAX_TOKENS_CAP = 8192
AGENT_S_RANGE = (200.0, 330.0)
AGENT_S_MID = 265.0
MIN_VALID_STEPS = 12
N_TRACES = 4
MIN_EXPECT_TOKENS = 1


# ------------------------------------------------------------------ 트레이스 분석
def first_compaction_step(steps):
    """프롬프트 토큰이 직전보다 10% 넘게 줄어든 첫 step (ADK 이벤트 압축 흔적). 없으면 큰 수. (analysis/argtrace/build_sites.py 와 같은 정의)"""
    prev, first = 0, 10 ** 9
    for i, st in enumerate(steps):
        pt = (st.get("metrics") or {}).get("prompt_tokens")
        if pt:
            if prev and pt < prev * 0.9 and first == 10 ** 9:
                first = i
            prev = pt
    return first


def _end_of(step):
    obs = step.get("observation")
    if isinstance(obs, dict):
        e = (obs.get("extra") or {}).get("elapsed_s")
        if e is not None:
            return float(e)
    e = (step.get("extra") or {}).get("elapsed_s")
    return None if e is None else float(e)


def time_split(steps):
    """(llm_s, total_s, n_llm) — 모듈 docstring 의 정의."""
    prev_end, llm, total, n = 0.0, 0.0, 0.0, 0
    for st in steps:
        own = (st.get("extra") or {}).get("elapsed_s")
        end = _end_of(st)
        for v in (own, end):
            if v is not None:
                total = max(total, float(v))
        if st.get("source") == "agent" and (st.get("metrics") or {}).get("completion_tokens") and own is not None:
            llm += max(0.0, float(own) - prev_end)
            n += 1
        if end is not None:
            prev_end = max(prev_end, end)
    return llm, total, n


def compute_f(traces):
    """traces: [steps 리스트] -> dict(f, llm_s, total_s, n_traces, n_llm_calls, per_trace)."""
    per, L, T, N = [], 0.0, 0.0, 0
    for steps in traces:
        llm, total, n = time_split(steps)
        per.append(dict(llm_s=round(llm, 2), total_s=round(total, 2), n_llm=n))
        L, T, N = L + llm, T + total, N + n
    return dict(f=(L / T) if T else float("nan"), llm_s=round(L, 2), total_s=round(T, 2), n_traces=len(traces), n_llm_calls=N, per_trace=per)


def valid_steps(steps):
    """압축 이전에서 요청을 재구성할 수 있는 step 인덱스: agent step, metrics 에 prompt/completion 토큰, 앞에 user 이벤트가 있음."""
    fc = first_compaction_step(steps)
    out = []
    for i, st in enumerate(steps):
        m = st.get("metrics") or {}
        if i >= fc or st.get("source") != "agent" or not m.get("prompt_tokens") or not m.get("completion_tokens"):
            continue
        if not any(s.get("source") == "user" for s in steps[:i]):
            continue
        out.append(i)
    return out


def select_traces(cands, n=N_TRACES):
    """cands: [dict(task, repo_group('fastapi'|'rich'|...), agent_wall_s, n_valid)] -> 고른 task 리스트(결정적).
    조건: 에이전트 시간 200~330초(경계 포함), 압축 이전 유효 스텝 >= 12.
    규칙: 구간 중앙 265초에 가까운 순(동률은 task id 사전순)으로 n 개를 고르되, fastapi 와 rich 가 각각 1개 이상이어야 한다.
          앞 n 개에 한 저장소가 없으면 그 저장소의 가장 가까운 후보로, 고른 것 중 가장 먼 것(다른 저장소가 1개뿐이면 그 저장소는 제외)을 바꾼다.
    조건을 만족하는 조합이 없으면 ValueError."""
    ok = [c for c in cands if AGENT_S_RANGE[0] <= c["agent_wall_s"] <= AGENT_S_RANGE[1] and c["n_valid"] >= MIN_VALID_STEPS]
    ok.sort(key=lambda c: (abs(c["agent_wall_s"] - AGENT_S_MID), c["task"]))
    picked = ok[:n]
    for need in ("fastapi", "rich"):
        if not any(c["repo_group"] == need for c in picked):
            repl = next((c for c in ok if c["repo_group"] == need), None)
            if repl is None:
                raise ValueError(f"조건을 만족하는 {need} 후보가 없다")
            other = "rich" if need == "fastapi" else "fastapi"
            droppable = [c for c in picked if c["repo_group"] != need and (sum(x["repo_group"] == other for x in picked) > 1 or c["repo_group"] not in ("fastapi", "rich"))]
            victim = max(droppable, key=lambda c: (abs(c["agent_wall_s"] - AGENT_S_MID), c["task"]))
            picked = [c for c in picked if c is not victim] + [repl]
            picked.sort(key=lambda c: (abs(c["agent_wall_s"] - AGENT_S_MID), c["task"]))
    if len(picked) < n or not all(any(c["repo_group"] == g for c in picked) for g in ("fastapi", "rich")):
        raise ValueError("선택 규칙을 만족하는 조합이 없다")
    return [c["task"] for c in picked]


# ------------------------------------------------------------------ 요청 구성 (커널과 로컬 DRYRUN 이 같은 함수를 쓴다)
def tag_for(arm, rnd="m"):
    """캐시 분리용 표식. arm 별로 다르고 길이가 같다(prefix cache 가 arm 사이에서 공유되지 않게)."""
    return f"{arm}-{rnd}"


def with_tag(messages, tag):
    """system 메시지 맨 앞에 한 줄 표식을 붙인 복사본. 트레이스 메시지는 건드리지 않는다. (토큰 수 +약 8, 모든 arm 동일)"""
    msgs = json.loads(json.dumps(messages))
    assert msgs and msgs[0]["role"] == "system", [m["role"] for m in msgs[:2]]
    msgs[0]["content"] = f"[lorabench {tag}]\n" + msgs[0]["content"]
    return msgs


def request_body(model, messages, tools, completion_tokens, tag):
    """chat 요청: 트레이스와 같은 messages·tools, temperature 0, max_tokens = min_tokens = 기록된 completion_tokens(상한 8192), ignore_eos."""
    n = int(min(max(int(completion_tokens), MIN_EXPECT_TOKENS), MAX_TOKENS_CAP))
    return {"model": model, "messages": with_tag(messages, tag), "tools": tools, "temperature": 0, "max_tokens": n, "min_tokens": n,
            "ignore_eos": True, "stream": False, "chat_template_kwargs": {"enable_thinking": True}}, n


PROBE_TOKENS = 64
PROBE_TEXT = "Reply with the single word OK and nothing else."
WARM_CAP = 256
PRELIM_N = 3


def probe_bodies(model, n=PROBE_TOKENS):
    """min_tokens/ignore_eos 적용 여부 탐침 (S0 기동 직후, 측정 A0 0개인 시점). 짧은 답(thinking off)이라 미적용 서버에서는 n 보다 훨씬 일찍 끝난다.
    probe = min=max=n + ignore_eos, control = 같은 메시지를 max_tokens=n 만(min_tokens·ignore_eos 없음). 반환 (probe_body, control_body)."""
    base = {"model": model, "messages": [{"role": "user", "content": PROBE_TEXT}], "temperature": 0, "stream": False, "chat_template_kwargs": {"enable_thinking": False}}
    return dict(base, max_tokens=n, min_tokens=n, ignore_eos=True), dict(base, max_tokens=n)


def judge_min_tokens_probe(n, probe_completion, control_completion, probe_ok=True, control_ok=True):
    """-> 'PASS' | 'FAIL' | 'INDETERMINATE'.
    PASS: probe == n 이고 control < n (min_tokens 가 실제로 작동). FAIL: probe != n (또는 probe 요청 실패). INDETERMINATE: probe == n 인데 control 도 n(또는 실패) — 답이 원래 길어 구분 불가."""
    if not probe_ok or probe_completion != n:
        return "FAIL"
    if control_ok and control_completion is not None and control_completion < n:
        return "PASS"
    return "INDETERMINATE"


def prelim_violation(rec):
    """A0 본 측정 첫 PRELIM_N 요청의 예비 검사: 요청은 성공했는데 completion 이 기록값과 다르면 True."""
    return bool(rec.get("ok") and not rec.get("completion_match"))


def pick_warm_request(traces):
    """arm 측정 직전 워밍업 대상: 이 arm 이 보낼 트레이스들 중 trace_prompt_tokens 가 가장 큰 요청 (동률이면 앞선 것). 반환 (trace_id, request) 또는 None."""
    best = None
    for tr in traces:
        for rq in tr["requests"]:
            if best is None or rq["trace_prompt_tokens"] > best[1]["trace_prompt_tokens"]:
                best = (tr["trace"], rq)
    return best


def warm_tokens(recorded):
    return min(int(recorded), WARM_CAP)


def make_record(arm, rnd, trace, step, expect, usage, seconds, ok=True, error=None, model=None, trace_prompt_tokens=None, seq=None):
    usage = usage or {}
    return {"arm": arm, "round": rnd, "trace": trace, "step": step, "seq": seq, "model": model, "ok": bool(ok), "error": error,
            "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"), "expect_completion": expect,
            "completion_match": bool(ok and usage.get("completion_tokens") == expect), "trace_prompt_tokens": trace_prompt_tokens,
            "seconds": round(float(seconds), 4)}


# ------------------------------------------------------------------ 시간 가드 (커널 계획 + DRYRUN 시험)
S1_START_EST_S = 28 * 60     # 서버 기동 실측 범위 상한
ATTACH_EST_S = 15 * 60       # 부착 확인(과제 2개)
GUARD_MARGIN = 1.3           # 소요 추정 안전 계수
SAVE_RESERVE_S = 90


def remaining_s(total_limit_s, elapsed_s):
    return total_limit_s - SAVE_RESERVE_S - elapsed_s


def guard_s0_repeat(total_limit_s, elapsed_s, d_a0_s, t_trace1_s):
    """S0 끝의 반복 확인(A0, 트레이스 1)을 해도 이후 필수 단계(S1 기동 + 부착 확인 + A1·A2 본 측정)가 남는가."""
    need = t_trace1_s * GUARD_MARGIN + S1_START_EST_S + ATTACH_EST_S + 2 * d_a0_s * GUARD_MARGIN
    return remaining_s(total_limit_s, elapsed_s) >= need


def guard_s1_base(total_limit_s, elapsed_s, d_a0_s, t_trace1_s):
    """A1·A2 본 측정 후 S1-base(참고, A0 한 번 분량)를 하고도 반복 확인(트레이스 1, A1) 몫이 남는가. 안 남으면 S1-base 부터 건너뛴다."""
    need = d_a0_s * GUARD_MARGIN + t_trace1_s * GUARD_MARGIN
    return remaining_s(total_limit_s, elapsed_s) >= need


def guard_s1_repeat(total_limit_s, elapsed_s, t_trace1_s):
    return remaining_s(total_limit_s, elapsed_s) >= t_trace1_s * GUARD_MARGIN


def guard_pair(total_limit_s, elapsed_s, t_next_pair_est_s):
    """A1·A2 본 측정에서 다음 트레이스 쌍을 시작해도 되는가."""
    return remaining_s(total_limit_s, elapsed_s) >= t_next_pair_est_s * GUARD_MARGIN


def sha256_json(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def is_finite(x):
    return isinstance(x, (int, float)) and math.isfinite(x)
