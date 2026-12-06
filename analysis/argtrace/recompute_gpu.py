"""GPU 재생 결과 독립 재계산 (t_7cd16dfa) — python3 analysis/argtrace/recompute_gpu.py [raw.jsonl]

replay_raw.jsonl 의 원문 240개에 replay_lib.classify_sample 을 다시 적용하고(커널 값은 읽지 않는다),
커널 요약(replay_summary.json)과 나란히 비교한다. 추가 보고(카드 코멘트 #148·#150·#152):
 - 사전등록 15곳 판정 vs 유효 14곳(b05 제외) 민감도
 - 조건별 '4096 토큰 안에 도구 호출 없음' 샘플 비율
 - 호출 2개 이상 샘플 수, 호출 단위 깨짐 비율
 - 닫는 문자 보정 규칙(#152)으로 다시 센 분포와 M
 - shape별 개수, clean 인데 closer=none 호출 수
대회 본문은 출력하지 않는다(예시는 값을 <code>로 가린다).
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import replay_lib as RL  # noqa: E402
import vllm_shim as shim  # noqa: E402

D = RL.D
RAW = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data/replay_gpu/replay_raw.jsonl")
SUMMARY = os.path.join(os.path.dirname(RAW), "replay_summary.json")
BUNDLE_TOOLS = {"v16": "v16_navskill", "v17": "v17_navskill2", "v9_budgetfit": "v9_budgetfit", "v10_temp10": "v10_temp10"}
INVALID = {"b05_v17_rich_3772_s29"}


def load_required():
    return {k: RL.required_keys(json.load(open(os.path.join(ROOT, "data/replay", f"tools_{b}.json")))) for k, b in BUNDLE_TOOLS.items()}


def corrected_closer(rec_text, base):
    """#152 보정: shape=unterminated 의 2단계. span 의 마지막 글자 -> RAW_CLOSER -> UNPAIRED_CLOSER."""
    tool_token = "<|tool_call>" in rec_text
    region = rec_text[rec_text.index("<|tool_call>"):] if tool_token else rec_text
    segs = [sg.split("<tool_call|>")[0] for sg in region.split("<|tool_call>") if sg.strip()] if tool_token else [region]
    odd = [sg for sg in segs if sg.count(D) % 2 == 1]
    if not odd:
        return base
    span = odd[0][odd[0].rindex(D) + len(D):].rstrip()
    if span.endswith("}"):
        span = span[:-1].rstrip()
    if span and span[-1] in "`\"'":
        return RL.CLOSER_NAME[span[-1]]
    m = RL.RAW_CLOSER.search(region)
    if m:
        return RL.CLOSER_NAME[m.group(1)]
    m = RL.UNPAIRED_CLOSER.search(odd[0][odd[0].rindex(D) + len(D):])
    return RL.CLOSER_NAME[m.group(1)] if m else base


def call_level(text, required):
    """호출 단위 (총 호출 수, 깨진 호출 수). 호출 i 의 원문 segment 는 <|tool_call> 분할 i 번째."""
    _, content, calls = shim.serve_pipeline(text)
    tool_token = "<|tool_call>" in text
    region = text[text.index("<|tool_call>"):] if tool_token else text
    segs = [sg.split("<tool_call|>")[0] for sg in region.split("<|tool_call>") if sg.strip()] if tool_token else [region]
    nb = 0
    for i, (name, args) in enumerate(calls):
        args = args or {}
        bad = any(isinstance(v, str) and RL.TAIL.search(v) for v in args.values()) or any(not RL.KEY_OK.match(str(k)) for k in args)
        if not bad and i < len(segs) and segs[i].count(D) % 2 == 1:
            bad = True
        if not bad and required.get(name) and not required[name].issubset(args):
            bad = True
        nb += bad
    return len(calls), nb


def mask(text):
    """대회 코드 가리기: 구조(도구 이름·키·구분자·닫는 문자)만 남기고 값은 <code>."""
    region = text[text.index("<|tool_call>"):] if "<|tool_call>" in text else text
    region = region.split("<tool_call|>")[0] + ("<tool_call|>" if "<tool_call|>" in region else "")
    parts = region.split(D)
    out = []
    for i, p in enumerate(parts):
        if i % 2 == 0:
            # 문자열 밖 구간: 구조 글자(이름·키·쉼표·괄호)뿐일 때만 그대로. 닫히지 않은 문자열 때문에 값이 섞이면 <code>
            out.append(p if (len(p) < 80 and re.fullmatch(r"(<\|tool_call>)?(call:\w+\{)?[\w\s,:{}\[\]]*(<tool_call\|>)?", p)) else "<code>")
        else:  # 값: 꼬리(닫는 문자+쉼표+다음키 / 끝 닫는 문자 / } )만 남긴다
            m = RL.TAIL.search(p)
            tail = p[m.start():] if m else ""
            if not m:
                t = p.rstrip()
                tail = t[-1] if t and t[-1] in "`\"'" else ""
                tail = tail + p[len(p.rstrip()):][:0]
            out.append("<code>" + tail)
    return D.join(out) if False else "".join(
        (x if i % 2 == 0 else f"{D}{x}{D}" if i < len(parts) - 1 else f"{D}{x}") for i, x in enumerate(out))


def pct(a, b):
    return "n/a" if not b else f"{a}/{b}={a / b:.3f}"


def main():
    required = load_required()
    rows = [json.loads(l) for l in open(RAW)]
    recs = []
    for r in rows:
        v = RL.classify_sample(r["text"], required[r["bundle"]])
        v2 = dict(v)
        if v["status"] == "broken" and v["shape"] == "unterminated":
            v2["closer"] = corrected_closer(r["text"], v["closer"])
        nc, nbk = call_level(r["text"], required[r["bundle"]]) if v["has_call"] else (0, 0)
        recs.append(dict(site_id=r["site_id"], group=r["group"], cond=r["cond"], sample=r["sample"], finish=r["finish_reason"],
                         n_tokens=r["n_tokens"], merged_closer_tokens=r.get("merged_closer_tokens", 0), n_calls=nc, n_broken_calls=nbk,
                         text=r["text"], **v, closer_corr=v2["closer"]))
    sites_meta = {s: {"group": next(x["group"] for x in recs if x["site_id"] == s)} for s in sorted({x["site_id"] for x in recs})}
    S15 = RL.summarize(recs, sites_meta)
    valid = [x for x in recs if x["site_id"] not in INVALID]
    S14 = RL.summarize(valid, {k: v for k, v in sites_meta.items() if k not in INVALID})
    ks = json.load(open(SUMMARY))

    # 커널 요약과 비교
    print("== 커널 요약 vs 재계산 ==")
    same = all(S15["cells"][c][f] == ks["cells"][c][f] for c in S15["cells"] for f in ("n_samples", "n_call", "n_broken", "broken_closers", "shapes"))
    print("cells(n_call/n_broken/closers/shapes) 일치:", same, "| R0 kernel", ks["R0"], "recomputed", S15["R0"], "| R1", ks["R1"], S15["R1"], "| R2", ks["R2"], S15["R2"])
    for tag, S in (("15곳(사전등록)", S15), ("유효14곳(b05 제외)", S14)):
        c = S["cells"]
        print(f"\n== 판정 {tag} ==")
        for g in ("broken", "normal"):
            print(f"  A_{g}: {pct(c['A_' + g]['n_broken'], c['A_' + g]['n_call'])}   B_{g}: {pct(c['B_' + g]['n_broken'], c['B_' + g]['n_call'])}")
        print("  R0", S["R0"], "R1", S["R1"], "R1_parts", S.get("R1_parts"), "R2", S["R2"], "|", S["verdict"])
        print("  M(커널식)", S["M"]["closer_backtick_or_quote"], "/", S["M"]["A_broken_samples"], "=", S["M"]["ratio"], "confirmed", S["M"]["confirmed"], S["M"]["closers"])
    print("\n판정 15곳 vs 14곳 R1/R2 일치:", (S15["R1"], S15["R2"]) == (S14["R1"], S14["R2"]))

    # 조건별 통계
    print("\n== 조건별 (A/B × 전체) ==")
    for cond in ("A", "B"):
        rr = [x for x in recs if x["cond"] == cond]
        nocall = [x for x in rr if not x["has_call"]]
        fin = collections.Counter(x["finish"] for x in rr)
        multi = [x for x in rr if x["n_calls"] >= 2]
        tc = sum(x["n_calls"] for x in rr)
        tb = sum(x["n_broken_calls"] for x in rr)
        print(f" {cond}: 샘플 {len(rr)}, 호출없음 {pct(len(nocall), len(rr))} (status {dict(collections.Counter(x['status'] for x in nocall))}), finish {dict(fin)}, "
              f"호출>=2 샘플 {len(multi)}, 호출 단위 깨짐 {pct(tb, tc)}")
        for grp in ("broken", "normal"):
            g = [x for x in rr if x["group"] == grp]
            gc = [x for x in g if x["has_call"]]
            gm = [x for x in g if x["n_calls"] >= 2]
            print(f"    {grp}: 호출없음 {pct(len(g) - len(gc), len(g))}, 호출>=2 샘플 {len(gm)}, 호출단위 깨짐 {pct(sum(x['n_broken_calls'] for x in g), sum(x['n_calls'] for x in g))}, 샘플단위 {pct(sum(x['broken'] for x in gc), len(gc))}")

    # 닫는 문자 (커널식 vs 보정)
    print("\n== 닫는 문자 분포 (깨진 샘플) ==")
    for cond in ("A", "B"):
        for scope, flt in (("all", lambda x: True), ("broken", lambda x: x["group"] == "broken"), ("normal", lambda x: x["group"] == "normal")):
            b = [x for x in recs if x["cond"] == cond and x["broken"] and flt(x)]
            print(f" {cond}_{scope} n={len(b)}  커널식 {dict(collections.Counter(x['closer'] for x in b))}  보정 {dict(collections.Counter(x['closer_corr'] for x in b))}")
    ab = [x for x in recs if x["cond"] == "A" and x["broken"]]
    mq = sum(x["closer_corr"] in ("backtick", "dquote", "squote") for x in ab)
    print(f" M(보정) = {mq}/{len(ab)} = {mq / len(ab) if ab else None:.3f}  (>=0.90 이면 확정) -> confirmed {mq / len(ab) >= 0.9 if ab else None}")
    ab14 = [x for x in ab if x["site_id"] not in INVALID]
    mq14 = sum(x["closer_corr"] in ("backtick", "dquote", "squote") for x in ab14)
    print(f" M(보정, 14곳) = {mq14}/{len(ab14)} = {mq14 / len(ab14):.3f}")
    print(" 보정으로 바뀐 판정(closer):", [(x["site_id"], x["cond"], x["sample"], x["closer"], x["closer_corr"]) for x in recs if x["broken"] and x["closer"] != x["closer_corr"]])

    # shape / clean-none
    print("\n== shape별 (깨진 샘플) ==")
    for cond in ("A", "B"):
        print(f" {cond}: {dict(collections.Counter(x['shape'] for x in recs if x['cond'] == cond and x['broken']))}")
    print("clean 인데 closer=none:", {c: sum(1 for x in recs if x['cond'] == c and x['status'] == 'clean' and x['closer'] == 'none') for c in 'AB'})

    # 지점별
    print("\n== 지점별 깨짐 (샘플 단위: 깨진/호출있음, 호출없음 수) ==")
    print("site | group | A | B | A_closer(corr) | B_closer(corr) | A호출>=2 | B호출>=2")
    for s in sorted(sites_meta):
        row = [s, sites_meta[s]["group"]]
        for c in "AB":
            g = [x for x in recs if x["site_id"] == s and x["cond"] == c]
            gc = [x for x in g if x["has_call"]]
            row.append(f"{sum(x['broken'] for x in gc)}/{len(gc)} (nocall {len(g) - len(gc)})")
        for c in "AB":
            row.append(str(dict(collections.Counter(x["closer_corr"] for x in recs if x["site_id"] == s and x["cond"] == c and x["broken"]))))
        for c in "AB":
            row.append(str(sum(1 for x in recs if x["site_id"] == s and x["cond"] == c and x["n_calls"] >= 2)))
        print(" | ".join(row))

    # 원문 예시 (값은 <code>)
    print("\n== 원문 예시 (값 가림) ==")
    shown = set()
    for cond, want in (("A", "backtick"), ("A", "dquote"), ("B", "backtick")):
        for x in recs:
            if x["cond"] == cond and x["broken"] and x["closer_corr"] == want and (cond, want) not in shown and x["shape"] == "absorb":
                shown.add((cond, want))
                print(f"[{cond} {x['site_id']} sample {x['sample']} shape={x['shape']} closer={x['closer_corr']}]\n  {mask(x['text'])}")
                break
    json.dump(dict(S15={k: S15[k] for k in ("R0", "R1", "R2", "verdict", "M")}, S14={k: S14[k] for k in ("R0", "R1", "R2", "verdict", "M")}),
              open(os.path.join(os.path.dirname(RAW), "recompute_out.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
