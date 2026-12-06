#!/usr/bin/env python3
"""build_lora_train.py — P1 LoRA 학습/평가 데이터 변환 (CPU 전용, 학습·GPU 없음). 카드 t_9540641e §2-2.

입력(이미 만들어 둔 것, 수정하지 않는다):
  C1 학습  results/c1/sft_train/out.jsonl            (790)
  B 학습   results/gold_traj/sft_coder_only/run1/out.jsonl  (63)
  C1 평가  results/c1/sft_eval/out.jsonl             (206)  <- 학습에 쓰지 않음, 오프라인 평가(S6) 프롬프트용
출력(data/lora_p1/, git 제외):
  train.jsonl   한 줄 = {instance_id, source, n_tokens, input_ids, loss_spans, text}
  eval.jsonl    한 줄 = {instance_id, repo, prompt_messages, gold_first_edit, gold_edits, original_files, gold_after, ...}
  coder_tools.json / coder_system_wrap.json   (extract_coder_tools.py 가 하네스 코드 경로에서 뽑은 것, 여기서는 읽기만)
  manifest.json

학습 입력 = 실제 서빙 경로와 같게:
  - 템플릿: 서빙 모델(w4a16-ct)이 싣고 있는 chat_template.jinja = src/sft/gemma4_serve_chat_template.jinja (Kaggle 모델 v2 사본).
    (src/sft/gemma4_chat_template.jinja = HF 공개본 과는 문자열이 다르다. 같은 데이터에서 렌더 결과가 다른 샘플 수를 manifest 에 기록)
  - tools: coder 가 하네스에서 실제로 받는 도구 선언 9개(read_file, edit_file, run_command, get_status, submit_patch + 스킬 도구 4개)
  - system: 데이터의 system 지시문 + ADK 가 붙이는 꼬리(에이전트 이름 + 스킬 지시문, coder_system_wrap.json 의 post)
  - enable_thinking=False (v5 coder 는 include_thoughts false -> chat_template_kwargs enable_thinking False)
손실 마스크: assistant 가 생성하는 구간만 1.
  - 도구 호출 블록 `<|tool_call>...<tool_call|>` + 이어지는 `<|tool_response>`(vLLM 이 이 토큰에서 생성을 멈춘다: generation_config eos 50) = 1
  - `response:NAME{...}<tool_response|>`(도구 결과) = 0, system/user = 0
  - 마지막 assistant 문장 + `<turn|>` = 1
사용: .venv/bin/python src/sft/build_lora_train.py [--max-len 8192]
"""
from __future__ import annotations

import argparse
import difflib  # noqa: F401  (평가 지표는 kernel 쪽, 여기서는 gold 계산만)
import hashlib
import json
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[2]
sys.path.insert(0, str(SCRIPT.parent))
sys.path.insert(0, str(ROOT / "analysis"))

SERVE_TEMPLATE = SCRIPT.with_name("gemma4_serve_chat_template.jinja")
VENDORED_TEMPLATE = SCRIPT.with_name("gemma4_chat_template.jinja")
SYSTEM_MD = ROOT / "submissions" / "v5_hsiaosuan013" / "prompts" / "system.md"
SRC = {
    "c1_train": ROOT / "results/c1/sft_train/out.jsonl",
    "b_coder_only": ROOT / "results/gold_traj/sft_coder_only/run1/out.jsonl",
    "c1_eval": ROOT / "results/c1/sft_eval/out.jsonl",
}
EXPECTED_SHA = {"c1_train": "c0c7b648", "b_coder_only": "9129e67f", "c1_eval": "d8d4deb6"}
EXPECTED_N = {"c1_train": 790, "b_coder_only": 63, "c1_eval": 206}
OUT_DIR_DEFAULT = ROOT / "data" / "lora_p1"
TOK_DIR_DEFAULT = OUT_DIR_DEFAULT / "tok" / "serve_w4a16_ct"
EXPECTED_TOOLS = ["read_file", "edit_file", "run_command", "get_status", "submit_patch",
                  "list_skills", "load_skill", "load_skill_resource", "run_skill_script"]

# ------------------------------------------------------------------ rendering / mask
_ENV = None


def _env():
    global _ENV
    if _ENV is None:
        import jinja2
        import jinja2.ext
        from jinja2.sandbox import ImmutableSandboxedEnvironment

        def raise_exception(msg):
            raise jinja2.exceptions.TemplateError(msg)

        env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=[jinja2.ext.loopcontrols])
        env.globals["raise_exception"] = raise_exception
        _ENV = {"serve": env.from_string(SERVE_TEMPLATE.read_text(encoding="utf-8")),
                "vendored": env.from_string(VENDORED_TEMPLATE.read_text(encoding="utf-8"))}
    return _ENV


def render(messages, tools, *, which="serve", enable_thinking=False, add_generation_prompt=False) -> str:
    return _env()[which].render(messages=messages, tools=tools, bos_token="<bos>",
                                enable_thinking=enable_thinking, add_generation_prompt=add_generation_prompt)


_TURN_RE = re.compile(r"<\|turn>model\n(.*?)<turn\|>", re.S)
_CALL_RE = re.compile(r"<\|tool_call>.*?<tool_call\|>", re.S)
_RESP_RE = re.compile(r"<\|tool_response>response:.*?<tool_response\|>", re.S)
GEN_PREFIX = "<|channel>thought\n<channel|>"  # enable_thinking=False 일 때 서버(add_generation_prompt)가 첫 model 턴 앞에 붙이는 빈 생각 채널


def render_train(messages, tools, which="serve") -> str:
    """학습용 렌더: 서빙 시 첫 생성 위치와 같게 첫 `<|turn>model\\n` 뒤에 빈 생각 채널을 넣는다(이후 도구 응답 뒤 이어쓰기에는 접두 없음)."""
    text = render(messages, tools, which=which)
    i = text.index("<|turn>model\n") + len("<|turn>model\n")
    return text[:i] + GEN_PREFIX + text[i:]


def gen_prompt_prefix_ok(messages, tools, text: str) -> bool:
    """첫 assistant 턴 직전까지를 add_generation_prompt=True 로 렌더한 문자열이 학습 텍스트의 접두사와 같은가(= 서빙 입력과 같음)."""
    k = next(i for i, m in enumerate(messages) if m["role"] == "assistant")
    return text.startswith(render(messages[:k], tools, add_generation_prompt=True))


def char_mask_spans(text: str) -> list[tuple[int, int]]:
    """렌더링된 텍스트에서 assistant 가 생성하는 구간의 [start, end) 문자 범위. 순서대로, 겹침 없음."""
    spans: list[tuple[int, int]] = []
    for m in _TURN_RE.finditer(text):
        body_start, body_end = m.start(1), m.end(1)  # body_end 는 `<turn|>` 직전
        pos = body_start
        if text.startswith(GEN_PREFIX, pos):  # 서버가 넣는 프롬프트 쪽 접두: 손실 0
            pos += len(GEN_PREFIX)
        while pos < body_end:
            c = _CALL_RE.match(text, pos)
            if c:
                end = c.end()
                if text.startswith("<|tool_response>", end):  # 생성 정지 토큰도 assistant 가 낸다
                    end += len("<|tool_response>")
                    spans.append((pos, end))
                    r = _RESP_RE.match(text, end - len("<|tool_response>"))
                    if not r:
                        raise ValueError(f"tool_response block not found at {end}")
                    pos = r.end()  # response:... <tool_response|> = 0
                else:  # 응답 없이 호출로 끝나는 경우(렌더 규칙상 드묾) — 호출만 1
                    spans.append((pos, end))
                    pos = end
            else:
                # 마지막 문장(도구 호출 뒤 일반 텍스트) + `<turn|>`
                spans.append((pos, body_end + len("<turn|>")))
                pos = body_end
    return spans


def encode_with_mask(tok, text: str) -> dict[str, Any]:
    enc = tok.encode(text, add_special_tokens=False)
    ids, offs = enc.ids, enc.offsets
    spans = char_mask_spans(text)
    mask = [0] * len(ids)
    straddle = 0
    si = 0
    for i, (a, b) in enumerate(offs):
        while si < len(spans) and spans[si][1] <= a:
            si += 1
        if si < len(spans):
            s, e = spans[si]
            if a >= s and b <= e:
                mask[i] = 1
            elif a < e and b > s:  # 걸침
                straddle += 1
    # 토큰 구간 [s,e) 목록
    tspans, cur = [], None
    for i, m in enumerate(mask):
        if m and cur is None:
            cur = i
        if not m and cur is not None:
            tspans.append([cur, i])
            cur = None
    if cur is not None:
        tspans.append([cur, len(mask)])
    return {"ids": ids, "offsets": offs, "mask": mask, "tspans": tspans, "straddle": straddle, "char_spans": spans}


def decode_masked(tok, ids: list[int], tspans: list[list[int]]) -> list[str]:
    return [tok.decode(ids[s:e], skip_special_tokens=False) for s, e in tspans]


# ------------------------------------------------------------------ round trip (trace_to_sft 와 같은 파서 규칙)
def roundtrip_text(rendered: str, expected_calls: list[tuple[str, Any]]) -> dict[str, Any]:
    import trace_to_sft as t2s
    from transformers.utils.chat_parsing.response_parser import parse_response

    got = []
    for seg in re.findall(r"<\|turn>model\n(.*?)<turn\|>", rendered, flags=re.S):
        parsed = parse_response(seg, t2s._gemma4_template(), prefix="<|turn>model\n")
        for tc in parsed.get("tool_calls") or []:
            fn = tc["function"]
            a = fn["arguments"]
            if isinstance(a, str):
                a = json.loads(a)
            got.append((fn["name"], a))
    matched = sum(1 for x, y in zip(expected_calls, got) if x == y)
    return {"expected": len(expected_calls), "got": len(got), "matched": matched,
            "ok": len(got) == len(expected_calls) and matched == len(expected_calls)}


def expected_calls_of(messages) -> list[tuple[str, Any]]:
    return [(c["function"]["name"], json.loads(json.dumps(c["function"]["arguments"])))
            for m in messages for c in m.get("tool_calls", []) or []]


# ------------------------------------------------------------------ helpers
def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def dist(xs: list[int]) -> dict[str, Any]:
    if not xs:
        return {"n": 0}
    s = sorted(xs)
    p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
    return {"n": len(s), "min": s[0], "median": statistics.median(s), "p95": p95, "max": s[-1], "mean": round(sum(s) / len(s), 1)}


def with_wrap(messages: list[dict], wrap: dict) -> list[dict]:
    """데이터의 system 지시문 뒤에 ADK 꼬리(에이전트 이름 + 스킬 지시문)를 붙인 사본."""
    out = json.loads(json.dumps(messages))
    assert out[0]["role"] == "system"
    out[0]["content"] = wrap["pre"] + out[0]["content"] + wrap["post"]
    return out


def system_tail_ok(system_content: str) -> bool:
    """데이터의 system 이 v5 system.md 의 마지막 문단으로 끝나는지(= v5 coder 지시문을 쓴 데이터인지)."""
    tail = SYSTEM_MD.read_text(encoding="utf-8").strip().splitlines()[-1].strip()
    return system_content.rstrip().endswith(tail)


def apply_edits(content: str, edits: list[dict]) -> tuple[str | None, int]:
    """하네스 edit_file 도구와 같은 함수(swegemma.edit.apply_replacement; 실패 시 ValueError)로 편집을 순서대로 적용."""
    from swegemma.edit import apply_replacement

    cur, n_ok = content, 0
    for e in edits:
        try:
            r = apply_replacement(cur, e["old_string"], e["new_string"], filepath=e.get("filepath", "file"),
                                  allow_multiple=bool(e.get("allow_multiple", False)))
        except ValueError:
            return None, n_ok
        cur, n_ok = r.new_content, n_ok + 1
    return cur, n_ok


# ------------------------------------------------------------------ eval record
def build_eval_record(row: dict, wrap: dict, tok, raw_root: Path, tasks_eval: dict[str, dict]) -> dict[str, Any]:
    msgs = row["messages"]
    # 첫 edit_file 직전까지: 첫 edit_file 호출이 든 assistant 턴 앞에서 자른다
    cut = next(i for i, m in enumerate(msgs) if m["role"] == "assistant"
               and any(c["function"]["name"] == "edit_file" for c in m.get("tool_calls", []) or []))
    prompt = msgs[:cut]
    first = next(c for c in msgs[cut]["tool_calls"] if c["function"]["name"] == "edit_file")["function"]
    gold_edits = [c["function"]["arguments"] for m in msgs for c in m.get("tool_calls", []) or []
                  if c["function"]["name"] == "edit_file"]
    iid = row["instance_id"]
    files = sorted({e["filepath"] for e in gold_edits})
    originals, gold_after, ok_all = {}, {}, True
    for fp in files:
        p = raw_root / iid / fp
        if not p.is_file():
            originals[fp], gold_after[fp], ok_all = None, None, False
            continue
        with open(p, encoding="utf-8", newline="") as fh:  # 하네스 edit_file 과 같은 읽기(개행 변환 없음)
            orig = fh.read()
        after, n_ok = apply_edits(orig, [e for e in gold_edits if e["filepath"] == fp])
        originals[fp], gold_after[fp] = orig, after
        ok_all &= after is not None
    # 프롬프트 안 read_file 결과(파일 원문 일부)
    read_results = []
    for m in prompt:
        if m["role"] == "tool" and m.get("name") == "read_file":
            try:
                j = json.loads(m["content"])
                read_results.append({"filepath": j.get("filepath"), "content": j.get("content")})
            except Exception:
                pass
    rend = render(with_wrap(prompt, wrap), json.load(open(OUT_DIR_DEFAULT / "coder_tools.json")), add_generation_prompt=True)
    n_prompt_tokens = len(tok.encode(rend, add_special_tokens=False).ids)
    return {"instance_id": iid, "repo": tasks_eval.get(iid, {}).get("repo"), "prompt_messages": with_wrap(prompt, wrap),
            "n_prompt_tokens": n_prompt_tokens, "gold_first_edit": first["arguments"], "gold_edits": gold_edits,
            "original_files": originals, "gold_after": gold_after, "gold_edits_apply_ok": ok_all,
            "prompt_read_results": read_results, "n_prompt_assistant_turns": sum(m["role"] == "assistant" for m in prompt)}


# ------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR_DEFAULT)
    ap.add_argument("--tok-dir", type=Path, default=TOK_DIR_DEFAULT, help="서빙 모델 tokenizer.json 이 든 폴더")
    ap.add_argument("--max-len", type=int, default=8192)
    ap.add_argument("--limit", type=int, default=0, help="(테스트용) 소스당 앞 N개만")
    ap.add_argument("--thinking", choices=["off", "on"], default="off", help="on = LoRA v3 stage 1 (v10 single agent, thinking template, thought span loss 0)")
    ap.add_argument("--sft-dir", type=Path, default=ROOT / "results/lora_v3_s1", help="(--thinking on) dir with sft_train/ sft_eval/ out.jsonl")
    ap.add_argument("--selection", type=Path, default=ROOT / "analysis/lora_v3_s1/selection.json")
    ap.add_argument("--n-train", type=int, default=360)
    ap.add_argument("--n-eval", type=int, default=60)
    a = ap.parse_args(argv)
    if a.thinking == "on":
        if a.out_dir == OUT_DIR_DEFAULT:
            a.out_dir = V3_DIR_DEFAULT
        if a.max_len == 8192:
            a.max_len = 6144
        return main_v3(a)
    from tokenizers import Tokenizer

    import c1_contamination_check as cc
    import trace_to_sft as t2s

    out = a.out_dir
    tok = Tokenizer.from_file(str(a.tok_dir / "tokenizer.json"))
    tools = json.loads((out / "coder_tools.json").read_text())
    wrap = json.loads((out / "coder_system_wrap.json").read_text())
    assert [t["function"]["name"] for t in tools] == EXPECTED_TOOLS, "coder_tools.json 이 기대한 9개 도구가 아님"
    assert wrap["rendered_instruction_matches_captured_exactly"], "system wrap 캡처가 정확히 일치하지 않음"

    # ---- 입력 sha / 개수
    src_info, rows = {}, {}
    for k, p in SRC.items():
        sha = sha256_file(p)
        rows[k] = read_jsonl(p)
        if a.limit:
            rows[k] = rows[k][: a.limit]
        src_info[k] = {"path": str(p.relative_to(ROOT)), "sha256": sha, "n": len(rows[k])}
        if not a.limit:
            assert sha.startswith(EXPECTED_SHA[k]), f"{k} sha 불일치: {sha}"
            assert len(rows[k]) == EXPECTED_N[k], f"{k} 줄 수 {len(rows[k])} != {EXPECTED_N[k]}"
    # tools 필드가 None 이었다는 사실 기록
    tools_field_none = {k: sum(1 for r in rows[k] if r.get("tools") is None) for k in rows}

    # ---- V2 겹침 재검사 (두 가지 독립 경로)
    v2 = t2s.load_v2(None, t2s.DEFAULT_TASKS)
    v2_keys_cc = cc.v2_keys(t2s.DEFAULT_VALSET)
    tasks_train = {r["instance_id"]: r for r in read_jsonl(ROOT / "data/external/swe_rebench/tasks_train.jsonl")}
    tasks_eval = {r["instance_id"]: r for r in read_jsonl(ROOT / "data/external/swe_rebench/tasks_eval.jsonl")}

    def overlap(source: str, row: dict) -> list[str]:
        iid = row["instance_id"]
        prompt_text = next((m["content"] for m in row["messages"] if m["role"] == "user"), "")
        hits = []
        r = t2s.v2_overlap_reason(iid, prompt_text, v2)  # B(공개 과제 id 형식)에서 의미가 있다
        if r:
            hits.append("trace_to_sft:" + r)
        if source.startswith("c1"):  # C1 은 대회 저장소 전체 제외 규칙을 독립 스크립트 규칙으로 다시 검사
            repo = (tasks_train.get(iid) or tasks_eval.get(iid) or {}).get("repo", "")
            if not repo:
                hits.append("no_repo_mapping")
            if repo and cc.repo_tail_hit(repo):
                hits.append("repo_tail:" + repo)
            if cc.id_prefix_hit(iid):
                hits.append("id_prefix")
            n = cc.number_of(iid)
            if n and (repo.lower().split("/")[-1], n) in v2_keys_cc:
                hits.append("repo_number")
        if "## Hints:" in json.dumps(row["messages"], ensure_ascii=False):
            hits.append("hints_string")
        return hits

    overlap_report = {k: {"checked": len(rows[k]), "hits": {r["instance_id"]: overlap(k, r) for r in rows[k] if overlap(k, r)}}
                      for k in rows}
    n_overlap = sum(len(v["hits"]) for v in overlap_report.values())
    train_ids = {r["instance_id"] for k in ("c1_train", "b_coder_only") for r in rows[k]}
    eval_ids = {r["instance_id"] for r in rows["c1_eval"]}
    train_eval_overlap = sorted(train_ids & eval_ids)
    repos_train = {(tasks_train.get(r["instance_id"]) or {}).get("repo") for r in rows["c1_train"]}
    repos_eval = {(tasks_eval.get(r["instance_id"]) or {}).get("repo") for r in rows["c1_eval"]}
    if n_overlap or train_eval_overlap or (repos_train & repos_eval):
        print("V2/eval overlap FAIL", n_overlap, train_eval_overlap[:3], list(repos_train & repos_eval)[:3], file=sys.stderr)
        return 1

    # ---- 학습 데이터 변환
    kept, excluded, stats = [], [], {"render_differs_vs_vendored_hf_template": 0}
    per_src_lens: dict[str, list[int]] = {}
    roundtrip_total = roundtrip_ok = 0
    tools_in_prompt = 0
    straddle_total = 0
    system_tail_bad = 0
    n_masked_tokens = n_tokens_all = 0
    mask_check_fail = []
    gp_total = gp_match = 0
    span_parse_total = span_parse_ok = 0
    for source in ("c1_train", "b_coder_only"):
        for row in rows[source]:
            iid = row["instance_id"]
            if not system_tail_ok(row["messages"][0]["content"]):
                system_tail_bad += 1
            msgs = with_wrap(row["messages"], wrap)
            text = render_train(msgs, tools)
            if text != render_train(msgs, tools, which="vendored"):
                stats["render_differs_vs_vendored_hf_template"] += 1
            gp_ok = gen_prompt_prefix_ok(msgs, tools, text)
            gp_total += 1
            gp_match += gp_ok
            e = encode_with_mask(tok, text)
            straddle_total += e["straddle"]
            n = len(e["ids"])
            per_src_lens.setdefault(source, []).append(n)
            has_tools = text.count("<|tool>declaration:") == len(EXPECTED_TOOLS)
            tools_in_prompt += has_tools
            rt = roundtrip_text(text, expected_calls_of(row["messages"]))
            roundtrip_total += rt["expected"]
            roundtrip_ok += rt["matched"]
            # 구조 검사: 마스크 구간 수 = 도구 호출 수 + 1(마지막 문장), 첫 model 턴 이전은 마스크 0
            decoded = decode_masked(tok, e["ids"], e["tspans"])
            n_calls = len(expected_calls_of(row["messages"]))
            final_txt = row["messages"][-1]["content"]
            first_model = text.index("<|turn>model\n")
            ok_struct = (len(e["tspans"]) == n_calls + 1
                         and sum(d.startswith("<|tool_call>") for d in decoded) == n_calls
                         and decoded[-1] == final_txt + "<turn|>"
                         and e["char_spans"][0][0] > first_model)
            # 마스크 1인 토큰만 디코드한 호출 구간을 각각 파서로 되돌려 원래 호출과 같은지(마스크가 assistant 호출 내용과 정확히 같다는 증거)
            exp_calls = expected_calls_of(row["messages"])
            for d, ec in zip([d for d in decoded if d.startswith("<|tool_call>")], exp_calls):
                span_parse_total += 1
                seg = d[: -len("<|tool_response>")] if d.endswith("<|tool_response>") else d
                span_parse_ok += roundtrip_text("<|turn>model\n" + seg + "<turn|>", [ec])["ok"]
            if not ok_struct or not rt["ok"] or not has_tools or e["straddle"] or not gp_ok:
                mask_check_fail.append(iid)
            if n > a.max_len:
                excluded.append({"instance_id": iid, "source": source, "n_tokens": n, "reason": f"n_tokens>{a.max_len}"})
                continue
            n_tokens_all += n
            n_masked_tokens += sum(e["mask"])
            kept.append({"instance_id": iid, "source": source, "n_tokens": n, "input_ids": e["ids"],
                         "loss_spans": e["tspans"], "n_loss_tokens": sum(e["mask"]), "text": text})

    # ---- 평가 데이터
    raw_root = ROOT / "data/external/swe_rebench/raw_files"
    ev = [build_eval_record(r, wrap, tok, raw_root, tasks_eval) for r in rows["c1_eval"]]
    eval_bad = [r["instance_id"] for r in ev if not r["gold_edits_apply_ok"]]

    out.mkdir(parents=True, exist_ok=True)
    (out / "train.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), encoding="utf-8")
    (out / "eval.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ev), encoding="utf-8")
    all_lens = [n for v in per_src_lens.values() for n in v]
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": str(SCRIPT.relative_to(ROOT)), "script_sha256": sha256_file(SCRIPT),
        "serve_template": str(SERVE_TEMPLATE.relative_to(ROOT)), "serve_template_sha256": sha256_file(SERVE_TEMPLATE),
        "vendored_hf_template_sha256": sha256_file(VENDORED_TEMPLATE),
        "tokenizer": str((a.tok_dir / "tokenizer.json").relative_to(ROOT)) if a.tok_dir.is_relative_to(ROOT) else str(a.tok_dir),
        "tokenizer_sha256": sha256_file(a.tok_dir / "tokenizer.json"),
        "render": {"enable_thinking": False, "add_generation_prompt": False, "tools": "coder_tools.json (9)", "system": "data system + coder_system_wrap.post",
                   "first_model_turn_has_no_empty_thought_prefix": True},
        "inputs": src_info, "tools_field_in_inputs_none": tools_field_none,
        "system_tail_matches_v5_system_md": {"bad": system_tail_bad},
        "train": {"n_candidates": sum(len(per_src_lens[k]) for k in per_src_lens), "n_included": len(kept), "n_excluded": len(excluded),
                  "excluded": excluded, "by_source_included": {k: sum(1 for r in kept if r["source"] == k) for k in per_src_lens},
                  "max_len": a.max_len, "sha256": sha256_file(out / "train.jsonl"),
                  "tokens_total_included": n_tokens_all, "loss_tokens_total": n_masked_tokens,
                  "token_dist_all_candidates": dist(all_lens), "token_dist_by_source": {k: dist(v) for k, v in per_src_lens.items()},
                  "token_dist_included": dist([r["n_tokens"] for r in kept])},
        "eval": {"n": len(ev), "sha256": sha256_file(out / "eval.jsonl"), "gold_edits_apply_failed": eval_bad,
                 "prompt_tokens_dist": dist([r["n_prompt_tokens"] for r in ev]),
                 "n_files_with_original": sum(1 for r in ev for v in r["original_files"].values() if v is not None),
                 "n_files_total": sum(len(r["original_files"]) for r in ev)},
        "checks": {
            "tools_declared_in_prompt": {"n": len(kept) + len(excluded), "ok": tools_in_prompt},
            "roundtrip_calls": {"expected": roundtrip_total, "matched": roundtrip_ok},
            "masked_call_spans_roundtrip": {"total": span_parse_total, "ok": span_parse_ok},
            "serving_prefix_equals_train_prefix": {"total": gp_total, "match": gp_match,
                                                   "note": "첫 assistant 턴 직전까지 add_generation_prompt=True 렌더 == 학습 텍스트 접두사"},
            "mask_structure_fail": mask_check_fail, "token_straddles_mask_boundary": straddle_total,
            "render_serve_vs_vendored_hf_differs": stats["render_differs_vs_vendored_hf_template"],
            "roundtrip_parser": "transformers gemma4 response_template (trace_to_sft._gemma4_template); 실제 vLLM gemma4 파서는 로컬에 없음",
        },
        "v2_overlap_recheck": {"v2_valset_sha256": v2["valset_sha256"], "n_v2_ids": len(v2["ids"]), "n_v2_keys_trace_to_sft": len(v2["keys"]),
                               "tasks_sha256": v2["tasks_sha256"], "hits_total": n_overlap, "per_source": {k: {"checked": v["checked"], "hits": len(v["hits"])} for k, v in overlap_report.items()},
                               "train_eval_instance_overlap": len(train_eval_overlap), "train_eval_repo_overlap_c1": len(repos_train & repos_eval)},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("train", "checks", "v2_overlap_recheck")}, indent=1, ensure_ascii=False)[:6000])
    print("eval:", manifest["eval"])
    bad = bool(mask_check_fail or roundtrip_ok != roundtrip_total or tools_in_prompt != len(kept) + len(excluded) or straddle_total or eval_bad or system_tail_bad
               or span_parse_ok != span_parse_total or gp_match != gp_total)
    return 1 if bad else 0


# =====================================================================================================================
# --thinking on : LoRA v3 stage 1 (kanban t_101c783c, design_stage1.md). v10 single agent, serving template with
# enable_thinking=True.  The existing (thinking off) path above is untouched.
#
# Training text (reviewer corrections 1-2): every assistant message carries a one-sentence mechanical placeholder thought
# (reasoning_content -> `<|channel>thought\n..\n<channel|>` drawn by the serve template; the final summary gets one too).
# Loss 1 = `<|tool_call>..<tool_call|>` (+ the `<|tool_response>` stop token); loss 0 = thought channels, tool responses,
# system/user, summary after submit. The first token after every tool response is `<|channel>` (loss 0).
# =====================================================================================================================
THOUGHT_RE = re.compile(r"<\|channel>thought\n.*?<channel\|>", re.S)
V3_DIR_DEFAULT = ROOT / "data" / "lora_v3"
V3_TOOLS = ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch",
            "get_code_neighbors", "search_similar_code", "get_code_subgraph"]
ADK_SUFFIX = '\n\n\nYou are an agent. Your internal name is "swe_agent".'
FINAL_THOUGHT = "The patch is submitted, so reply with a short summary."


def placeholder_thought(call: dict) -> str:
    """One mechanical sentence per action (reviewer correction 2). No task id, no issue text, no identifiers from the arguments."""
    name = call["function"]["name"]
    args = call["function"]["arguments"]
    cmd = args.get("command", "") if isinstance(args, dict) else ""
    if name == "run_command":
        return ("Check that the edited module still imports." if cmd.startswith(("python -c", "python -m py_compile"))
                else "Search the repository to locate the code related to the issue.")
    return {"read_file": "Read the relevant lines of the file before editing.",
            "edit_file": "Apply the fix with a minimal edit.",
            "write_file": "Create the file that the fix needs.",
            "submit_patch": "The change is verified, so submit the patch."}.get(name, "Continue with the next step.")


def with_reasoning(messages: list[dict]) -> list[dict]:
    """Copy: every assistant message with tool calls gets reasoning_content = placeholder (the serve template draws it as
    `<|channel>thought\n..\n<channel|>` before the call; ADK/LiteLLM hand thoughts back as reasoning_content)."""
    out = json.loads(json.dumps(messages))
    for m in out:
        if m["role"] == "assistant" and m.get("tool_calls"):
            m["reasoning_content"] = placeholder_thought(m["tool_calls"][0])
    return out


def render_think(messages, tools, add_generation_prompt=False) -> str:
    """Serving render with enable_thinking=True (messages as given)."""
    return render(messages, tools, enable_thinking=True, add_generation_prompt=add_generation_prompt)


def render_train_think(messages, tools) -> str:
    """Training text = template render with placeholder thoughts + a thought channel before the final summary (the template
    draws reasoning only for messages with tool calls)."""
    text = render_think(with_reasoning(messages), tools)
    content = messages[-1]["content"]
    assert messages[-1]["role"] == "assistant" and not messages[-1].get("tool_calls")
    i = text.rindex("<tool_response|>") + len("<tool_response|>")
    assert text[i:].startswith(content), "final summary does not follow the last tool response"
    return text[:i] + f"<|channel>thought\n{FINAL_THOUGHT}\n<channel|>" + text[i:]


def strip_thought_channels(text: str) -> str:
    return THOUGHT_RE.sub("", text)


def char_spans_think(text: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """(loss spans, thought spans). Loss 1 = `<|tool_call>..<tool_call|>` + the `<|tool_response>` stop token.
    Loss 0 = thought channels, tool responses, system/user, the summary after submit_patch."""
    loss, thought = [], []
    for m in _TURN_RE.finditer(text):
        pos, body_end = m.start(1), m.end(1)
        while pos < body_end:
            t = THOUGHT_RE.match(text, pos)
            if t:
                thought.append((pos, t.end()))
                pos = t.end()
                continue
            c = _CALL_RE.match(text, pos)
            if c:
                end = c.end()
                if text.startswith("<|tool_response>", end):
                    loss.append((pos, end + len("<|tool_response>")))
                    r = _RESP_RE.match(text, end)
                    if not r:
                        raise ValueError("tool_response block not found")
                    pos = r.end()
                else:
                    loss.append((pos, end))
                    pos = end
            else:
                pos = body_end   # summary text (loss 0)
    return loss, thought


def encode_think(tok, text: str) -> dict[str, Any]:
    enc = tok.encode(text, add_special_tokens=False)
    ids, offs = enc.ids, enc.offsets
    loss, thought = char_spans_think(text)
    mask, straddle = [0] * len(ids), 0
    for i, (a, b) in enumerate(offs):
        for s, e in loss:
            if a >= s and b <= e:
                mask[i] = 1
            elif a < e and b > s:
                straddle += 1
    tspans, cur = [], None
    for i, m_ in enumerate(mask):
        if m_ and cur is None:
            cur = i
        if not m_ and cur is not None:
            tspans.append([cur, i])
            cur = None
    if cur is not None:
        tspans.append([cur, len(mask)])
    thought_loss = sum(mask[i] for i, (a, b) in enumerate(offs) for s, e in thought if a < e and b > s)
    # first token right after every tool response block: must be `<|channel>` with loss 0
    after_ok, after_n = 0, 0
    for r in re.finditer(r"<tool_response\|>", text):
        after_n += 1
        e_ = r.end()
        j = next((i for i, (a, b) in enumerate(offs) if a == e_), None)
        if j is not None and text.startswith("<|channel>", e_) and mask[j] == 0:
            after_ok += 1
    return {"ids": ids, "mask": mask, "tspans": tspans, "straddle": straddle, "thought_loss_sum": thought_loss,
            "n_thought_spans": len(thought), "after_response_total": after_n, "after_response_ok": after_ok}


def load_v10_assets(v3_dir: Path) -> dict[str, Any]:
    req = json.loads((v3_dir / "v10_request.json").read_text())
    tools = req["tools"]
    assert [t["function"]["name"] for t in tools] == V3_TOOLS, "v10 request tools are not the 9 expected"
    sysm = req["messages"][0]["content"]
    return {"tools": tools, "system_request": sysm, "sampling": {k: v for k, v in req.items() if k not in ("messages", "tools")}}


def wrap_v10(messages: list[dict], assets: dict) -> list[dict]:
    """Trace system (= compiled instruction) -> the system text the model really receives (ADK suffix)."""
    out = json.loads(json.dumps(messages))
    assert out[0]["role"] == "system"
    if not out[0]["content"].endswith(ADK_SUFFIX.strip()):
        out[0]["content"] = out[0]["content"] + ADK_SUFFIX
    assert out[0]["content"].strip() == assets["system_request"].strip(), "system != captured v10 request system"
    return out


def build_train_sample(row: dict, assets: dict, tok, max_len: int) -> dict[str, Any]:
    msgs = wrap_v10(row["messages"], assets)
    tools = assets["tools"]
    plain = render_think(msgs, tools)                    # what the serving side re-renders as context (no thoughts)
    text = render_train_think(msgs, tools)
    assert strip_thought_channels(text) == plain
    k = next(i for i, m in enumerate(msgs) if m["role"] == "assistant")
    first_prefix_ok = text.startswith(render_think(msgs[:k], tools, add_generation_prompt=True))
    step_ok = all(plain.startswith(render_think(msgs[:j], tools, add_generation_prompt=True))
                  for j, m in enumerate(msgs) if m["role"] == "assistant")
    e = encode_think(tok, text)
    rt = roundtrip_text(text, expected_calls_of(row["messages"]))
    return {"instance_id": row["instance_id"], "text": text, "n_tokens": len(e["ids"]), "input_ids": e["ids"],
            "loss_spans": e["tspans"], "n_loss_tokens": sum(e["mask"]), "thought_loss_sum": e["thought_loss_sum"],
            "n_thought_spans": e["n_thought_spans"], "straddle": e["straddle"], "first_prefix_ok": first_prefix_ok,
            "step_prefix_ok": step_ok, "roundtrip": rt, "n_calls": len(expected_calls_of(row["messages"])),
            "after_response_ok": e["after_response_ok"] == e["after_response_total"],
            "n_tokens_ok": len(e["ids"]) <= max_len}


def main_v3(a) -> int:
    from tokenizers import Tokenizer
    out, tok = a.out_dir, Tokenizer.from_file(str(a.tok_dir / "tokenizer.json"))
    assets = load_v10_assets(out)
    sel = json.loads((a.selection).read_text())["selected"]
    rank = {(e["split"], e["instance_id"]): e["rank"] for e in sel}
    res: dict[str, Any] = {}
    kept_all: dict[str, list] = {}
    for split, target in (("train", a.n_train), ("eval", a.n_eval)):
        rows = read_jsonl(a.sft_dir / f"sft_{split}" / "out.jsonl")
        rows.sort(key=lambda r: rank[(split, r["instance_id"])])
        built = [build_train_sample(r, assets, tok, a.max_len) for r in rows]
        excl = {"length": [], "roundtrip": [], "prefix": [], "mask": []}
        kept = []
        for s in built:
            if not s["n_tokens_ok"]:
                excl["length"].append(s["instance_id"])
            elif not s["roundtrip"]["ok"]:
                excl["roundtrip"].append(s["instance_id"])
            elif not (s["first_prefix_ok"] and s["step_prefix_ok"]):
                excl["prefix"].append(s["instance_id"])
            elif s["thought_loss_sum"] or s["straddle"] or not s["after_response_ok"]:
                excl["mask"].append(s["instance_id"])
            elif len(kept) < target:
                kept.append(s)
        res[split] = {"n_resolved_candidates": len(rows), "n_kept": len(kept), "target": target,
                      "excluded": {k: len(v) for k, v in excl.items()}, "excluded_ids": excl,
                      "roundtrip_fail_rate": round(len(excl["roundtrip"]) / max(1, len(rows)), 4),
                      "tokens": dist([s["n_tokens"] for s in kept]),
                      "tokens_all_candidates": dist([s["n_tokens"] for s in built]),
                      "thought_loss_sum_total": sum(s["thought_loss_sum"] for s in built),
                      "n_thought_spans_total": sum(s["n_thought_spans"] for s in built),
                      "loss_tokens_total": sum(s["n_loss_tokens"] for s in kept)}
        kept_all[split] = kept
    out.mkdir(parents=True, exist_ok=True)
    ev_ids = {s_["instance_id"] for s_ in kept_all["eval"]}
    ev_rows = [r for r in read_jsonl(a.sft_dir / "sft_eval" / "out.jsonl") if r["instance_id"] in ev_ids]
    ev_rows.sort(key=lambda r: rank[("eval", r["instance_id"])])
    prompts, pinfo = build_eval_prompts(ev_rows, assets, tok, a)
    (out / "eval_prompts.jsonl").write_text("".join(json.dumps(p_, ensure_ascii=False) + "\n" for p_ in prompts), encoding="utf-8")
    res["eval_prompts"] = pinfo
    (out / "train.jsonl").write_text("".join(json.dumps({k: s[k] for k in ("instance_id", "n_tokens", "input_ids", "loss_spans", "n_loss_tokens", "text")}, ensure_ascii=False) + "\n" for s in kept_all["train"]), encoding="utf-8")
    (out / "eval_pairs_ids.txt").write_text("".join(s["instance_id"] + "\n" for s in kept_all["eval"]))
    (out / "train_ids.txt").write_text("".join(s["instance_id"] + "\n" for s in kept_all["train"]))
    man = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "script_sha256": sha256_file(SCRIPT),
           "serve_template_sha256": sha256_file(SERVE_TEMPLATE), "tokenizer_sha256": sha256_file(a.tok_dir / "tokenizer.json"),
           "thinking": "on", "max_len": a.max_len, "sampling_v10": assets["sampling"], "result": res,
           "train_sha256": sha256_file(out / "train.jsonl"), "eval_prompts_sha256": sha256_file(out / "eval_prompts.jsonl"),
           "n_train": len(kept_all["train"]), "n_eval_pairs": len(kept_all["eval"]), "n_eval_prompts": len(prompts), "tokens": res["train"]["tokens"]}
    (out / "manifest_train.json").write_text(json.dumps(man, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "excluded_ids"} for k, v in res.items()}, indent=1, default=str))
    return 0 if all(res[k]["n_kept"] >= 1 for k in ("train", "eval")) else 1


def _json_args(messages: list[dict]) -> list[dict]:
    """tool_call arguments JSON string -> dict (vLLM parses them before applying the chat template)."""
    out = json.loads(json.dumps(messages))
    for m in out:
        for c in m.get("tool_calls", []) or []:
            if isinstance(c["function"]["arguments"], str):
                c["function"]["arguments"] = json.loads(c["function"]["arguments"] or "{}")
    return out


def build_mid_prompts(tok, assets, n: int = 30, seed: int = 20261106, tol: float = 0.03, restore_fn=None) -> tuple[list[dict], dict]:
    """Design input (ii): mid-state prompts from n real v10 GPU traces (public tasks; EVAL ONLY, never training).
    The step is chosen with a fixed seed among steps before the first context compaction whose local render
    (serve template, thinking on, tools) matches the trace's recorded prompt_tokens within `tol`.
    restore_fn(trace_path, step_index) -> messages; default (None) = analysis/argtrace/replay_plan.restore_messages (v3 behaviour, unchanged)."""
    import glob
    import random as _r
    sys.path.insert(0, str(ROOT / "analysis" / "argtrace"))
    import replay_plan as rp
    files = sorted(glob.glob(str(ROOT / "data/compare_*_gpu/compare/v10_temp10/traces/trace_*.json")))
    by_task: dict[str, list[str]] = {}
    for f in files:
        by_task.setdefault(Path(f).stem[len("trace_"):], []).append(f)
    rng = _r.Random(seed)
    tasks = sorted(by_task)
    rng.shuffle(tasks)
    order = [by_task[t][0] for t in tasks] + [f for t in tasks for f in by_task[t][1:]]
    out, tried, bad = [], 0, 0
    for f in order:
        if len(out) >= n:
            break
        steps = json.loads(Path(f).read_text(encoding="utf-8"))["steps"]
        prev, fc = 0, 10 ** 9
        for i, st in enumerate(steps):
            pt = (st.get("metrics") or {}).get("prompt_tokens")
            if pt:
                if prev and pt < prev * 0.9 and fc == 10 ** 9:
                    fc = i
                prev = pt
        cands = [i for i, st in enumerate(steps) if st.get("source") == "agent" and i >= 4 and i < fc and (st.get("metrics") or {}).get("prompt_tokens")]
        rng.shuffle(cands)
        for i in cands:
            tried += 1
            msgs = (restore_fn or rp.restore_messages)(f, i)
            if not msgs or msgs[-1]["role"] != "tool":
                continue
            msgs = _json_args(wrap_v10(msgs, assets))
            ntok = len(tok.encode(render_think(msgs, assets["tools"], add_generation_prompt=True), add_special_tokens=False).ids)
            rec_pt = steps[i]["metrics"]["prompt_tokens"]
            if abs(ntok - rec_pt) <= tol * rec_pt:
                out.append({"id": f"mid:{Path(f).stem[len('trace_'):]}:{Path(f).parent.parent.parent.parent.name}:{i}", "kind": "mid",
                            "prompt_messages": msgs, "local_prompt_tokens": ntok, "recorded_prompt_tokens": rec_pt})
                break
            bad += 1
    return out, {"n": len(out), "candidate_steps_tried": tried, "render_mismatch_gt_tol": bad, "tol": tol, "n_traces_available": len(files)}


def build_eval_prompts(eval_rows: list[dict], assets, tok, a) -> tuple[list[dict], dict]:
    recs = []
    for r in eval_rows:
        msgs = wrap_v10(r["messages"], assets)
        recs.append({"id": "initial:" + r["instance_id"], "kind": "initial", "prompt_messages": msgs[:2]})
        cut = next(i for i, m in enumerate(msgs) if m["role"] == "assistant" and any(c["function"]["name"] == "edit_file" for c in m.get("tool_calls", []) or []))
        first = next(c for c in msgs[cut]["tool_calls"] if c["function"]["name"] == "edit_file")["function"]["arguments"]
        recs.append({"id": "preedit:" + r["instance_id"], "kind": "preedit", "prompt_messages": msgs[:cut], "gold_file": first["filepath"]})
    mid, info = build_mid_prompts(tok, assets)
    return recs + mid, {"mid": info, "n_initial": len(eval_rows), "n_preedit": len(eval_rows), "n_mid": len(mid)}


if __name__ == "__main__":
    sys.exit(main())
