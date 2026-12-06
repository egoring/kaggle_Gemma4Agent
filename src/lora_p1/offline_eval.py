"""P1 오프라인 평가 지표 (카드 t_9540641e S6). 순수 파이썬(+ 하네스 swegemma.edit). 커널에 그대로 내장되고 pytest 로 고정한다.

한 평가 레코드(data/lora_p1/eval.jsonl 한 줄) = 첫 edit_file 직전까지의 대화(prompt_messages) + 그 과제의 정답 편집·원본 파일.
모델이 다음 assistant 턴 하나를 만든다. 지표(전체 분모 = 평가 레코드 수, 실패는 0 으로 센다; 조건부 값도 같이 보고):
  (a) parse_ok      응답에 도구 호출이 1개 이상 있고, 모두 알려진 도구 이름 + JSON 객체 인자이고, 본문에 닫히지 않은 `<|tool_call>` 이 없다
  (b) first_edit    첫 도구 호출이 edit_file
  (c) old_exact1    edit_file 의 old_string 이 그 파일 원문에 **정확히 한 번** 나온다(원문 = eval.jsonl original_files[filepath]; 하네스 edit_file 의 exact 단계와 같은 `str.count`)
  (d) similarity    모델 편집을 하네스 edit_file 과 같은 함수로 적용한 파일과 정답 편집 전부를 적용한 파일의 difflib 줄 단위 유사도.
                    비교 파일 = 모델이 편집한 파일이 정답이 건드린 파일이면 그 파일, 아니면 정답의 첫 파일(원본 그대로).
                    편집이 없거나(도구 호출 아님·edit_file 아님) 적용 실패면 **원본 그대로**를 결과로 본다.
참고 값: similarity_noop(원본 vs 정답), similarity_oracle(정답의 첫 편집만 적용 vs 정답 전부) — d 를 해석하는 상·하한.
"""
from __future__ import annotations

import difflib
import json
from typing import Any

KNOWN_TOOLS = {"read_file", "edit_file", "run_command", "get_status", "submit_patch",
               "list_skills", "load_skill", "load_skill_resource", "run_skill_script"}


def to_openai_messages(messages: list[dict]) -> list[dict]:
    """데이터셋 메시지(arguments=dict) -> OpenAI chat 요청 형식(arguments=JSON 문자열)."""
    out = []
    for m in messages:
        m = json.loads(json.dumps(m))
        for c in m.get("tool_calls", []) or []:
            if not isinstance(c["function"]["arguments"], str):
                c["function"]["arguments"] = json.dumps(c["function"]["arguments"], ensure_ascii=False)
        if m["role"] == "assistant" and m.get("content") is None:
            m["content"] = ""
        out.append(m)
    return out


def parse_choice(choice: dict) -> dict[str, Any]:
    """vLLM chat completion choice -> {calls:[{name,args,ok}], content, finish, parse_ok, reason}."""
    msg = choice.get("message") or {}
    content = msg.get("content") or ""
    raw = msg.get("tool_calls") or []
    calls, bad = [], []
    for c in raw:
        fn = c.get("function") or {}
        name, a = fn.get("name"), fn.get("arguments")
        try:
            args = json.loads(a) if isinstance(a, str) else a
        except Exception:
            args = None
        ok = name in KNOWN_TOOLS and isinstance(args, dict)
        calls.append({"name": name, "args": args if isinstance(args, dict) else None, "ok": ok})
        if not ok:
            bad.append(name)
    unclosed = "<|tool_call>" in content  # 파서가 못 읽은 도구 호출이 본문에 남음
    reason = None
    if not calls:
        reason = "no_tool_call"
    elif bad:
        reason = f"bad_call:{bad[:2]}"
    elif unclosed:
        reason = "unparsed_tool_call_text"
    return {"calls": calls, "content": content, "finish": choice.get("finish_reason"),
            "parse_ok": reason is None, "reason": reason}


def line_ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.splitlines(keepends=True), b.splitlines(keepends=True), autojunk=False).ratio()


def _apply(content: str, e: dict) -> str | None:
    from swegemma.edit import apply_replacement

    try:
        r = apply_replacement(content, e["old_string"], e["new_string"], filepath=e.get("filepath", "file"),
                              allow_multiple=bool(e.get("allow_multiple", False)))
    except ValueError:
        return None
    return r.new_content


def gold_all(rec: dict) -> dict[str, str]:
    """정답 편집 전부 적용한 파일들(빌드 때 계산해 둔 gold_after 를 그대로 쓴다)."""
    return rec["gold_after"]


def changed_lines(before: str, after: str) -> list[str]:
    """before -> after 에서 바뀐 줄만(+/-) 순서대로. 파일 전체 유사도가 포화되는 문제를 피하기 위한 보조 지표용."""
    out = []
    for ln in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0):
        if ln.startswith(("+++", "---", "@@")):
            continue
        out.append(ln)
    return out


def diff_ratio(a: list[str], b: list[str]) -> float:
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def score_record(rec: dict, parsed: dict) -> dict[str, Any]:
    calls = parsed["calls"]
    first = calls[0] if calls else None
    is_edit = bool(first and first["ok"] and first["name"] == "edit_file")
    args = first["args"] if is_edit else None
    fp = args.get("filepath") if args else None
    orig = rec["original_files"].get(fp) if fp else None
    has_args = bool(args and isinstance(args.get("old_string"), str) and isinstance(args.get("new_string"), str))
    old_exact1 = bool(is_edit and has_args and orig is not None and args["old_string"] != "" and orig.count(args["old_string"]) == 1)
    applied, after = False, None
    if is_edit and has_args and orig is not None:
        after = _apply(orig, {**args, "filepath": fp})
        applied = after is not None
    gold_files = gold_all(rec)
    f0 = next(iter(gold_files))
    # 비교 대상 파일: 모델이 편집한 파일이 정답이 건드린 파일이면 그 파일, 아니면 정답의 첫 파일(그 파일은 모델이 안 바꿈 = 원본 그대로)
    tgt = fp if (fp in gold_files and orig is not None) else f0
    base_txt = rec["original_files"][tgt]
    result_txt = after if (applied and tgt == fp and after is not None) else base_txt
    sim = line_ratio(result_txt, gold_files[tgt])
    # 보조 지표 d2: 바뀐 줄만 비교(원본->모델 결과 vs 원본->정답). 편집 없음/적용 실패 = 빈 diff -> 0
    d2 = diff_ratio(changed_lines(base_txt, result_txt), changed_lines(base_txt, gold_files[tgt]))
    return {"instance_id": rec["instance_id"], "parse_ok": parsed["parse_ok"], "parse_reason": parsed["reason"],
            "d2_diff_similarity": round(d2, 6),
            "first_call": first["name"] if first else None, "first_edit": is_edit,
            "edit_filepath": fp, "filepath_in_gold": bool(fp in gold_files) if fp else False,
            "old_exact1": old_exact1, "edit_applied": applied, "similarity": round(sim, 6),
            "n_calls": len(calls), "finish": parsed["finish"]}


def reference_similarities(rec: dict) -> dict[str, float]:
    """지표 d 를 해석하는 상·하한: 편집 없음(원본)과 정답 첫 편집만 적용."""
    gold = rec["gold_after"]
    f0 = rec["gold_first_edit"]["filepath"]
    noop = line_ratio(rec["original_files"][f0], gold[f0])
    after = _apply(rec["original_files"][f0], {**rec["gold_first_edit"], "filepath": f0})
    oracle = line_ratio(after, gold[f0]) if after is not None else float("nan")
    return {"noop": noop, "oracle_first_edit": oracle}


def aggregate(scores: list[dict], refs: list[dict]) -> dict[str, Any]:
    n = len(scores)

    def rate(key):
        return round(sum(1 for s in scores if s[key]) / n, 4) if n else None

    edit = [s for s in scores if s["first_edit"]]
    return {"n": n, "a_parse_ok": rate("parse_ok"), "b_first_edit": rate("first_edit"), "c_old_exact1": rate("old_exact1"),
            "c_old_exact1_given_first_edit": round(sum(1 for s in edit if s["old_exact1"]) / len(edit), 4) if edit else None,
            "edit_applied": rate("edit_applied"),
            "d_similarity_mean": round(sum(s["similarity"] for s in scores) / n, 4) if n else None,
            "d2_diff_similarity_mean": round(sum(s["d2_diff_similarity"] for s in scores) / n, 4) if n else None,
            "d_similarity_mean_given_applied": (round(sum(s["similarity"] for s in scores if s["edit_applied"]) / max(1, sum(1 for s in scores if s["edit_applied"])), 4)),
            "ref_noop_mean": round(sum(r["noop"] for r in refs) / n, 4) if n else None,
            "ref_oracle_first_edit_mean": round(sum(r["oracle_first_edit"] for r in refs if r["oracle_first_edit"] == r["oracle_first_edit"]) / n, 4) if n else None,
            "first_call_counts": _count([s["first_call"] for s in scores]), "parse_fail_reasons": _count([s["parse_reason"] for s in scores if s["parse_reason"]])}


def _count(xs):
    out: dict[str, int] = {}
    for x in xs:
        out[str(x)] = out.get(str(x), 0) + 1
    return out


def compare(base: dict, lora: dict) -> dict[str, Any]:
    """lora - base 차이(%p / 절대값) + 카드 §3 결정 규칙 적용 결과."""
    d = {k: round(lora[k] - base[k], 4) for k in ("a_parse_ok", "b_first_edit", "c_old_exact1", "d_similarity_mean") if lora[k] is not None and base[k] is not None}
    pp = lambda x: round(100 * x, 2)  # noqa: E731
    dpp = {"a_pp": pp(d["a_parse_ok"]), "b_pp": pp(d["b_first_edit"]), "c_pp": pp(d["c_old_exact1"]), "d_abs": d["d_similarity_mean"]}
    if lora.get("d2_diff_similarity_mean") is not None and base.get("d2_diff_similarity_mean") is not None:
        dpp["d2_abs_supplementary"] = round(lora["d2_diff_similarity_mean"] - base["d2_diff_similarity_mean"], 4)  # 판정 규칙에는 쓰지 않는다(카드 규칙은 d)
    if dpp["a_pp"] < -5 or dpp["b_pp"] < -5:
        verdict = "DO_NOT_SUBMIT (a 또는 b 가 base 대비 -5%p 보다 나쁨)"
    elif (dpp["c_pp"] >= 10 or dpp.get("d2_abs_supplementary", float("-inf")) >= 0.10) and dpp["a_pp"] >= 0:
        verdict = "PROPOSE_V8_SUBMISSION (c +10%p 이상 또는 d2 +0.10 이상, a 하락 없음; (d)는 기록만; 제출은 사용자 지시가 있을 때만)"
    else:
        verdict = "HOLD (그 사이: 결과 보고 후 판단 보류)"
    return {"diff": dpp, "verdict": verdict}
