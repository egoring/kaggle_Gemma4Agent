"""GPU 원문 재생 계획 초안 (t_741d8903) — 함수만. 이 카드에서는 실행하지 않는다(GPU 0).

목적: 깨진 인수가 나왔던 지점 10곳에서, 그 시점의 메시지를 trace에서 복원해 **파서 없이** 모델 원문을 받는다.
  원문에 틀린 닫는 문자(백틱 등)가 있으면 M(모델), 원문은 `<|"|>`로 정상인데 파싱 결과만 깨지면 P(파서).

붙이는 위치: 다음 GPU 실행(v10/v14/v18 비교 실행)의 마지막 단계. 그 실행이 이미 띄워 둔 vLLM 서버(같은 모델·같은 서빙 설정)를
그대로 쓰므로 추가 서버 기동 비용이 없다. 하네스·번들은 건드리지 않는다.

핵심 경로 (서버 플래그는 gemma4 파서가 켜진 채 그대로 — 파서를 거치지 않으려고 chat 엔드포인트 대신 completions 엔드포인트를 쓴다):
  1) POST /tokenize  {messages, tools, add_generation_prompt, chat_template_kwargs:{enable_thinking:true}} -> 서버 자신의 템플릿으로 렌더된 token ids
  2) POST /v1/completions {prompt: token_ids, skip_special_tokens:false, n:N, temperature/top_p/top_k: 번들 sampling}
     completions 엔드포인트는 tool/reasoning 파서를 적용하지 않으므로 `<|tool_call>…<tool_call|>` 원문이 그대로 온다.
  3) classify_raw(): 원문을 실제 파서 코드(vllm_shim; GPU 서버에서는 설치된 vllm)로 파싱하고 닫는 문자를 검사한다.
"""
import json
import os
import re
import urllib.request

D = '<|"|>'
KEY_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TAIL = re.compile(r"(`|\"|')?,\s*([A-Za-z_]\w*)\s*:$")


# ---------------------------------------------------------------- 1. 지점 고르기
def select_sites(cases_path, k=10):
    """data/argtrace/cases.jsonl 에서 k곳 선택 (결정적). 에피소드(인수가 달라지는 첫 사례)만 후보로 삼고
    (데이터셋, 도구, 닫는 문자 종류, 저장소) 층화 + 라운드로빈. 한 과제에서 2곳 넘게 뽑지 않는다."""
    rows = [json.loads(l) for l in open(cases_path, encoding="utf-8")]
    prev, eps = {}, []
    for r in rows:
        key = (r["bundle"], r["task"])
        sig = json.dumps(r["args"], sort_keys=True)
        if prev.get(key) != sig:
            eps.append(r)
        prev[key] = sig

    def kind(r):
        a = r["args"] or {}
        for v in a.values():
            if isinstance(v, str):
                m = TAIL.search(v)
                if m:
                    return f"closer:{m.group(1) or 'none'}"
        return "badkey" if any(not KEY_OK.match(str(x)) for x in a) else "missing"

    groups = {}
    for r in eps:
        groups.setdefault((r["dataset"], r["tool"], kind(r), r["repo"]), []).append(r)
    order = sorted(groups, key=lambda g: (g[0] == "abv2", g))  # 다음 실행과 같은 계열인 v16/v17을 먼저, abv2(v9/v10 번들)는 최대 5곳
    picked, per_task, n_ab = [], {}, 0
    while len(picked) < k and any(groups[g] for g in order):
        for g in order:
            if groups[g] and len(picked) < k:
                r = groups[g].pop(0)
                t = (r["bundle"], r["task"])
                if per_task.get(t, 0) >= 2 or (r["dataset"] == "abv2" and n_ab >= 5):
                    continue
                n_ab += r["dataset"] == "abv2"
                per_task[t] = per_task.get(t, 0) + 1
                picked.append(dict(bundle=r["bundle"], task=r["task"], step=r["step"], tool=r["tool"], kind=kind(r),
                                   dataset=r["dataset"], trace=r["trace"]))
    return picked


# ---------------------------------------------------------------- 2. 메시지 복원
def restore_messages(trace_path, step_index):
    """trace(ATIF 형식)에서 step_index 직전까지의 대화를 OpenAI chat 메시지로 복원한다.
    - system/user 단계 -> 그대로, agent 단계 -> assistant(content=message, tool_calls=파서 해석 후 인수), observation -> tool 메시지.
    - 실제 하네스는 이전 단계의 thought를 프롬프트에 넣지 못한다(vLLM이 reasoning_content를 읽지 않음, 대회 토론 확인) -> reasoning 은 넣지 않는다.
    - step_index 단계 자체(깨진 호출을 낸 단계)는 포함하지 않는다: 모델이 다시 만들어 내는 것이 목적."""
    steps = json.load(open(trace_path, encoding="utf-8"))["steps"]
    msgs = []
    for s in steps[:step_index]:
        src = s.get("source")
        if src == "system":
            msgs.append({"role": "system", "content": s["message"]})
        elif src == "user":
            msgs.append({"role": "user", "content": s["message"]})
        elif src == "agent":
            tcs = s.get("tool_calls") or []
            m = {"role": "assistant", "content": s.get("message") or ""}
            if tcs:
                m["tool_calls"] = [{"id": tc["tool_call_id"], "type": "function",
                                    "function": {"name": tc["function_name"],
                                                 "arguments": json.dumps(tc.get("arguments") or {}, ensure_ascii=False)}}
                                   for tc in tcs]
            msgs.append(m)
            obs = (s.get("observation") or {})
            content = obs.get("content")
            if tcs:
                content = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str)
                # 호출이 여러 개일 때 관찰이 하나로 합쳐져 있으면 첫 호출에만 붙인다(깨진 지점은 대부분 단일 호출).
                for j, tc in enumerate(tcs):
                    msgs.append({"role": "tool", "tool_call_id": tc["tool_call_id"], "content": content if j == 0 else ""})
    return msgs


def load_tool_schemas(path):
    """도구 선언(OpenAI tools 형식) 로드. trace에는 도구 스키마가 없다. GPU 실행 쪽에서 한 번 덤프해 둔 JSON 경로를 받는다.
    덤프 방법(실행 시점 TODO): 하네스가 vLLM에 보내는 요청의 `tools`를 그대로 저장한다
    (예: vLLM --enable-log-requests 가 아니라, 번들 기동 직후 ADK LiteLlm 어댑터의 function→tool_param 변환 결과를 json.dump).
    스키마가 실제 요청과 다르면 렌더된 프롬프트가 달라지므로 재생 결과의 신뢰도가 떨어진다 -> 덤프를 첫 단계에서 검증한다."""
    return json.load(open(path, encoding="utf-8"))


# ---------------------------------------------------------------- 3. 서버 호출 (파서 없는 경로)
def _post(url, body, timeout=600):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def render_prompt_ids(base_url, model, messages, tools):
    r = _post(f"{base_url}/tokenize", {"model": model, "messages": messages, "tools": tools,
                                       "add_generation_prompt": True, "chat_template_kwargs": {"enable_thinking": True}})
    return r["tokens"]


MERGED = {"`,": 8347, '",': 827, "',": 963}  # serve_w4a16_ct tokenizer.json 의 '따옴표+쉼표' 병합 토큰 id (직접 확인)


def generate_raw(base_url, model, token_ids, n=8, sampling=None, max_tokens=4096):
    """파서를 거치지 않는 원문 n개. sampling 은 번들 agent.yaml 의 값을 그대로 넘긴다(재생이 실제 조건과 같아야 한다).
    logprobs=1 로 생성 토큰 문자열을 함께 받아 '`,' 같은 병합 토큰(MERGED)이 `<|"|>` 자리에 나왔는지 본다.
    반환: [(text, tokens)]"""
    body = {"model": model, "prompt": token_ids, "n": n, "max_tokens": max_tokens, "skip_special_tokens": False, "logprobs": 1}
    body.update(sampling or {})
    r = _post(f"{base_url}/v1/completions", body)
    return [(c["text"], (c.get("logprobs") or {}).get("tokens") or []) for c in r["choices"]]


def count_merged_closers(tokens):
    """생성 토큰 열에서 병합 토큰(`,  ",  ',)이 몇 번 나왔는지 — 이 토큰은 `<|"|>`+`,` 두 토큰을 대신하므로 닫는 문자 오류의 직접 증거."""
    return sum(1 for t in tokens if t in MERGED)


# ---------------------------------------------------------------- 4. 판정
def classify_raw(text):
    """원문 하나를 (verdict, detail)로. 파서는 실제 gemma4 파서 코드 사용(vllm_shim.parse_nonstream; 서버에는 vllm이 있으므로 ARGTRACE_REAL=1).
    verdict:
      no_call          도구 호출 없음
      clean            호출이 있고 모든 인수 키가 식별자이며 문자열 값이 `<|"|>` 쌍으로 닫힘
      M_wrong_closer   원문에서 `<|"|>` 짝이 맞지 않거나, 문자열 값 끝에 `` `,key: `` 꼴 꼬리가 파싱 결과에 남음 -> 모델이 닫는 문자를 틀림
      P_suspect        원문의 `<|"|>` 가 모두 쌍으로 맞는데도 파싱 결과에 비식별자 키/꼬리가 있음 -> 파서 쪽 의심 (사람이 원문 확인)"""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import vllm_shim as shim
    in_thought = "<|channel>" in text and "<channel|>" not in text
    if in_thought and "<|tool_call>" in text:
        return "mre_dropped", {}  # 서버(비스트리밍)에서는 reasoning으로 흡수되어 호출이 사라지는 경로 (포럼 MRE)
    calls, _ = shim.parse_nonstream(text.split("<channel|>", 1)[-1] if "<channel|>" in text else text)
    if not calls:
        return "no_call", {}
    body = text.split("<|tool_call>", 1)[-1]
    balanced = body.count(D) % 2 == 0
    bad = False
    for _, args in calls:
        for k, v in args.items():
            if not KEY_OK.match(str(k)) or (isinstance(v, str) and TAIL.search(v)):
                bad = True
    if not bad and balanced:
        return "clean", {}
    return ("M_wrong_closer" if (not balanced or bad) and _has_non_delim_closer(body) else "P_suspect"), {"balanced": balanced}


def _has_non_delim_closer(body):
    """`<|"|>` 로 열린 문자열의 끝에서 `<|"|>` 대신 백틱/따옴표 + ',키:' 가 나온 흔적."""
    return bool(re.search(r"[^>]([`\"']),\s*[A-Za-z_]\w*:" + re.escape(D), body))


# ---------------------------------------------------------------- 5. 실행 골격
def run_replay(base_url, model, sites, tools_path, sampling, out_path, n=8, max_tokens=4096):
    """sites(select_sites 결과)마다: 복원 -> 프롬프트 id -> 원문 n개 -> 판정 -> out_path(jsonl) 추가 기록.
    원문은 대회 코드 조각을 포함하므로 out_path 는 gitignore 대상(data/…)에 둔다."""
    tools = load_tool_schemas(tools_path)
    for s in sites:
        msgs = restore_messages(s["trace"], s["step"])
        ids = render_prompt_ids(base_url, model, msgs, tools)
        gens = generate_raw(base_url, model, ids, n=n, sampling=sampling, max_tokens=max_tokens)
        rec = dict(site={k: s[k] for k in ("bundle", "task", "step", "tool", "kind")}, prompt_tokens=len(ids),
                   verdicts=[classify_raw(t)[0] for t, _ in gens], merged_closer_tokens=[count_merged_closers(tk) for _, tk in gens],
                   raws=[t for t, _ in gens])
        with open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def estimate_minutes(n_sites=10, n=8, prompt_tokens=9000, completion_tokens=1500, decode_tok_s=34.0, prefill_s=4.0):
    """예상 시간 (분). n 개 샘플은 한 요청의 n=8 로 배치되므로 디코딩 시간은 샘플 수에 거의 비례하지 않는다고 보고 보수적으로 2배.
    기준 수치: 스모크 trace 306 호출 중앙값 prompt 9.0k/최대 16.5k 토큰, 완료 128 토큰 이상 호출의 디코딩 중앙값 34 tok/s(L4×4, 31B QAT)."""
    per_site = prefill_s + 2 * completion_tokens / decode_tok_s
    return n_sites * per_site / 60.0
