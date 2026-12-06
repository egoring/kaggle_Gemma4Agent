"""원문 재생 실험의 공용 함수 (t_a935a524) — 표준 라이브러리 + vllm_shim 만 사용. 커널에도 그대로 내장된다.

  strip_backticks(text)        조건 B 시스템 프롬프트 (백틱 문자만 지움) -> (새 텍스트, 지운 개수)
  classify_sample(text, ...)   모델 원문 하나 -> 판정 dict (파서는 실제 gemma4 서빙 경로: reasoning parser -> tool parser)
  summarize(records, ...)      샘플 판정 목록 -> 지표 + R0/R1/R2/M 판정 (사전 등록 수치 고정)

사전 등록(카드 본문, 변경 금지): R0_MIN=0.15, R1_B_OVER_A=0.5, R1_NORMAL_SLACK=0.10, M_CONFIRM=0.90.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

D = '<|"|>'
KEY_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# 문자열 값 끝의 `<닫는문자>,<다음키>:` 꼬리 (흡수 모양; reproduce.py·replay_plan.py 와 같은 정의)
TAIL = re.compile(r"(`|\"|')?\s*,\s*([A-Za-z_]\w*)\s*:$")
# 원문에서 닫는 문자 자리에 백틱/따옴표 + ',키:' 가 나온 흔적 (마지막 대안)
RAW_CLOSER = re.compile(r"([`\"'])\s*,\s*[A-Za-z_]\w*\s*:")
# 짝 없는 <|"|> 뒤에서 처음 나오는 `닫는문자 + (쉼표 | } | 끝)` (마지막 키·단일 키·숫자 값 흡수 모양)
UNPAIRED_CLOSER = re.compile(r"([`\"'])\s*(?:,|}|$)")
CLOSER_NAME = {"`": "backtick", '"': "dquote", "'": "squote"}
MERGED_TOKENS = ("`,", '",', "',")  # 토크나이저의 '따옴표+쉼표' 병합 토큰 문자열 (id 8347/827/963)

R0_MIN = 0.15
R1_B_OVER_A = 0.5
R1_NORMAL_SLACK = 0.10
M_CONFIRM = 0.90


def strip_backticks(text):
    n = text.count("`")
    return text.replace("`", ""), n


def required_keys(tools):
    """OpenAI tools 목록 -> {도구 이름: 필수 키 집합}"""
    out = {}
    for t in tools or []:
        f = t.get("function", t)
        out[f["name"]] = set((f.get("parameters") or {}).get("required") or [])
    return out


def _calls_via_server_path(text):
    """vLLM 비스트리밍 서빙 경로 그대로: reasoning parser -> (content 에서) tool parser. 실제 파서 코드(ARGTRACE_REAL=1 이면 설치된 vllm)."""
    import vllm_shim as shim
    _, content, calls = shim.serve_pipeline(text)
    return calls, content


def classify_sample(text, required=None):
    """원문 하나 -> dict(status, has_call, broken, shape, closer, tools, raw_unbalanced, tool_token_present).
    status: no_call / mre_dropped(추론 채널 안의 호출이 서버에서 소실) / clean / broken
    broken(= 파서 결과가 깨짐, 카드 사전 등록 정의): 흡수(값 끝 `<닫는문자>,키:` 꼬리) / 키 오염(식별자 아닌 키) / 필수 키 누락
    closer: 깨진 호출에서 문자열을 닫은 문자 — backtick / dquote / squote / key_quote(키에 낀 따옴표) / none(필수 키 누락만); 정상은 delim(<|"|> 사용) 또는 none."""
    required = required or {}
    tool_token = "<|tool_call>" in text
    res = dict(status="no_call", has_call=False, broken=False, shape=None, closer="none", tools=[], raw_unbalanced=False,
               tool_token_present=tool_token)
    try:
        calls, _ = _calls_via_server_path(text)
    except Exception as e:  # 파서 예외도 기록한다 (호출 없음으로 취급)
        res["parser_error"] = repr(e)[:200]
        calls = []
    if not calls:
        if tool_token and "<|channel>" in text and "<channel|>" not in text:
            res["status"] = "mre_dropped"
        elif tool_token:  # <|tool_call> 가 있는데 파싱된 호출 0개 (길이 제한으로 잘림 등). R0 분모(has_call)는 그대로
            res["status"] = "unparsed_call"
        return res
    res["has_call"] = True
    res["tools"] = [n for n, _ in calls]
    region = text[text.index("<|tool_call>"):] if tool_token else text
    # 호출 단위 원문: <|tool_call> ... <tool_call|> (닫힘 없으면 끝까지). 호출 하나의 <|"|> 개수가 홀수면 문자열이 닫히지 않은 것.
    segs = [sg.split("<tool_call|>")[0] for sg in region.split("<|tool_call>") if sg.strip()] if tool_token else [region]
    odd = [sg for sg in segs if sg.count(D) % 2 == 1]
    res["raw_unbalanced"] = bool(odd)
    shape = None
    for name, args in calls:
        args = args or {}
        if any(isinstance(v, str) and TAIL.search(v) for v in args.values()):
            shape = shape or "absorb"
        elif any(not KEY_OK.match(str(k)) for k in args):
            shape = shape or "bad_key"
    if shape is None and odd:  # 흡수·키 오염이 없어도 닫히지 않은 문자열(마지막 키·단일 키·숫자 값 흡수)
        shape = "unterminated"
    if shape is None:
        for name, args in calls:
            if required.get(name) and not required[name].issubset(args or {}):
                shape = "missing_key"
                break
    if shape is None:
        res["status"] = "clean"
        res["closer"] = "delim" if D in region else "none"
        return res
    res.update(status="broken", broken=True, shape=shape)
    closer = None
    for _, args in calls:  # 1) 흡수된 값의 꼬리 group(1)
        for v in (args or {}).values():
            m = TAIL.search(v) if isinstance(v, str) else None
            if m and m.group(1) and closer is None:
                closer = CLOSER_NAME[m.group(1)]
    if closer is None and odd:  # 2) 짝 없는 <|"|>(호출 안의 마지막 것) 뒤의 첫 닫는 문자
        m = UNPAIRED_CLOSER.search(odd[0][odd[0].rindex(D) + len(D):])
        if m:
            closer = CLOSER_NAME[m.group(1)]
    if closer is None:  # 3) 마지막 대안: 원문 전체의 RAW_CLOSER
        m = RAW_CLOSER.search(region)
        if m:
            closer = CLOSER_NAME[m.group(1)]
    res["closer"] = closer or ("key_quote" if shape == "bad_key" else "none")
    return res


# ---------------------------------------------------------------- 요약
def _frac(num, den):
    return None if not den else num / den


def _agg(rows):
    n = len(rows)
    calls = [r for r in rows if r["has_call"]]
    broken = [r for r in calls if r["broken"]]
    closers = {}
    for r in broken:
        closers[r["closer"]] = closers.get(r["closer"], 0) + 1
    tools = {}
    for r in calls:
        for t in r["tools"]:
            tools[t] = tools.get(t, 0) + 1
    return dict(n_samples=n, n_call=len(calls), n_broken=len(broken), broken_frac=_frac(len(broken), len(calls)),
                n_no_call=sum(r["status"] == "no_call" for r in rows), n_unparsed_call=sum(r["status"] == "unparsed_call" for r in rows),
                n_mre_dropped=sum(r["status"] == "mre_dropped" for r in rows),
                n_raw_unbalanced=sum(r["raw_unbalanced"] for r in calls),
                broken_closers=closers, tools=tools, shapes={s: sum(r["shape"] == s for r in broken) for s in ("absorb", "bad_key", "unterminated", "missing_key")},
                merged_closer_tokens=sum(r.get("merged_closer_tokens", 0) for r in rows))


def summarize(records, sites_meta, skipped_sites=()):
    """records: 샘플 판정 dict 목록 (site_id, cond, group 필수). sites_meta: {site_id: {group, ...}}. -> summary dict"""
    out = dict(prereg=dict(R0_MIN=R0_MIN, R1_B_OVER_A=R1_B_OVER_A, R1_NORMAL_SLACK=R1_NORMAL_SLACK, M_CONFIRM=M_CONFIRM),
               skipped_sites=list(skipped_sites), cells={}, per_site={})
    for cond in ("A", "B"):
        for grp in ("broken", "normal"):
            out["cells"][f"{cond}_{grp}"] = _agg([r for r in records if r["cond"] == cond and r["group"] == grp])
        out["cells"][f"{cond}_all"] = _agg([r for r in records if r["cond"] == cond])
    for sid, meta in sites_meta.items():
        out["per_site"][sid] = {c: _agg([r for r in records if r["site_id"] == sid and r["cond"] == c]) for c in ("A", "B")}
        out["per_site"][sid]["group"] = meta.get("group")
    Ab, Bb = out["cells"]["A_broken"], out["cells"]["B_broken"]
    An, Bn = out["cells"]["A_normal"], out["cells"]["B_normal"]
    R0 = Ab["broken_frac"]
    out["R0"] = R0
    if R0 is None or R0 < R0_MIN:
        out["R1"], out["R2"] = False, False
        out["verdict"] = "R0 미달: 재생으로 현상이 재현되지 않음 -> 판정 불가" if R0 is not None else "판정 불가: 조건 A 깨진 지점에서 도구 호출 0개"
    else:
        c1 = Bb["broken_frac"] is not None and Bb["broken_frac"] <= R1_B_OVER_A * R0
        c2 = An["broken_frac"] is not None and Bn["broken_frac"] is not None and Bn["broken_frac"] <= An["broken_frac"] + R1_NORMAL_SLACK
        out["R1_parts"] = dict(R0_ge_015=True, B_broken_le_half_A=c1, B_normal_le_A_normal_plus_010=c2)
        out["R1"] = bool(c1 and c2)
        out["R2"] = not out["R1"]
        out["verdict"] = ("R1 지지: v19_nobacktick(v10에서 백틱만 제거)을 다음 비교 실행 후보로 올린다" if out["R1"]
                          else "R2 기각: 백틱 가설 기각, v18(도구 제거) 후보 유지")
    # M 확정 여부: 조건 A 전체에서 깨진 샘플 중 닫는 문자가 백틱·따옴표인 비율
    aall = out["cells"]["A_all"]
    nb = aall["n_broken"]
    mq = sum(aall["broken_closers"].get(k, 0) for k in ("backtick", "dquote", "squote"))
    out["M"] = dict(A_broken_samples=nb, closer_backtick_or_quote=mq, ratio=_frac(mq, nb), closers=aall["broken_closers"],
                    confirmed=(None if not nb else mq / nb >= M_CONFIRM),
                    note="분모=조건 A 전체 15곳의 깨진 샘플. key_quote(키에 낀 따옴표)·none은 분자에서 제외")
    out["incomplete"] = bool(skipped_sites)
    return out


def _selftest():
    ex = f"<|channel>thought\nplan<channel|><|tool_call>call:edit_file{{filepath:{D}a.py{D},new_string:{D}x`,old_string:{D}y{D}}}<tool_call|>"
    ok = f"<|channel>thought\nplan<channel|><|tool_call>call:edit_file{{filepath:{D}a.py{D},new_string:{D}x{D},old_string:{D}y{D}}}<tool_call|>"
    a, b = classify_sample(ex), classify_sample(ok)
    assert a["status"] == "broken" and a["closer"] == "backtick", a
    assert b["status"] == "clean" and b["closer"] == "delim", b
    print("selftest ok")


if __name__ == "__main__":
    _selftest()
