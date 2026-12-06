"""거꾸로 재현 (t_741d8903). 입력 data/argtrace/cases.jsonl (collect.py 산출, gitignore) — 출력 data/argtrace/repro_results.jsonl, repro_summary.json.

방법: 관찰된 (파서 해석 후) 인수에서 '파서에 넣으면 정확히 그 인수가 나오는 원문'을 역으로 구성하고,
실제 vLLM 0.19.1 Gemma4ToolParser.extract_tool_calls(vendor/ 원본 코드; vllm_shim.py)에 넣어 정확 일치를 확인한다.
대회 본문은 이 파일에 하드코딩하지 않는다(케이스 파일을 런타임에 읽을 뿐, 결과 요약에는 모양·건수만 남긴다).
가설별 대조는 직접 지어낸 문자열로 한다(fuzz_* 함수).
"""
import collections, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vllm_shim as shim  # noqa: E402
import collect  # noqa: E402

ROOT = collect.ROOT
D = '<|"|>'
KEY_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# 값 끝의 `<닫는문자>,<다음키>:` 꼬리 (흡수 모양)
TAIL = re.compile(r"(`|\"|')?,\s*([A-Za-z_]\w*)\s*:$")
CLOSER_NAME = {"`": "backtick", '"': "dquote", "'": "squote", None: "none"}


def fmt(v):
    """채팅 템플릿 format_argument과 같은 직렬화 (문자열은 <|"|> 로 감싼다)."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return D + v + D
    if isinstance(v, list):
        return "[" + ",".join(fmt(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ",".join(f"{k}:{fmt(x)}" for k, x in v.items()) + "}"
    raise TypeError(type(v))


def wrap(tool, body):
    return f"<|tool_call>call:{tool}{{{body}}}<tool_call|>"


def parse(tool, body):
    calls, _ = shim.parse_nonstream(wrap(tool, body))
    return calls[0][1] if calls else None


def classify(args):
    """(a) 흡수 꼬리  (b) 비식별자 키  (c) 필수 키 누락만  (d) 기타 — 배타적, 우선순위 a>b>c>d."""
    a = args or {}
    if any(isinstance(v, str) and TAIL.search(v) for v in a.values()):
        return "a"
    if any(not KEY_OK.match(str(k)) for k in a):
        return "b"
    return "c"  # 호출자가 missing/rejected 로 걸러 들어왔으므로 남는 것은 필수 키 누락


def closer_of(args):
    for v in (args or {}).values():
        if isinstance(v, str):
            m = TAIL.search(v)
            if m:
                return m.group(1)
    return None


# ---------------------------------------------------------------- 역구성 (H1 계열)
def invert_absorb(args, closer_override=None):
    """흡수 모양: [정상 항목들] + 흡수 항목(k=v+닫는문자+',nk:') + 이후 항목들(= 'nk' 값 안의 텍스트가 파서에 의해 쪼개진 찌꺼기).
    원문 = 정상 항목은 표준 직렬화, 흡수 항목은 닫는 문자를 <|"|> 대신 X 로 쓰고 ',nk:<|"|>' + 찌꺼기 텍스트 + <|"|>.
    반환: 후보 원문 body 목록(찌꺼기 끝처리 변형)."""
    items = list(args.items())
    idx = next(i for i, (k, v) in enumerate(items) if isinstance(v, str) and TAIL.search(v))
    pre, (k, v), post = items[:idx], items[idx], items[idx + 1:]
    m = TAIL.search(v)
    body_v = v[: m.start()]
    closer = m.group(1) if closer_override is None else closer_override
    head = ",".join(f"{kk}:{fmt(vv)}" for kk, vv in pre)
    head = (head + ",") if head else ""
    absorbed = f"{k}:{D}{body_v}{closer or ''},{m.group(2)}:{D}"
    # 찌꺼기 항목 사이 구분: 값이 ',' 에서 끊겼다면 쉼표는 파서가 건너뛰어 사라지고(sep=','), ']' '}' 에서 끊겼다면
    # 그 글자가 다음 키의 첫 글자가 된다(sep=''). 모호한 경계는 두 경우를 모두 시도한다.
    import itertools
    opts = []
    for kk, _ in post[1:]:
        opts.append([""] if kk[:1] in ("]", "}") else ["", ","])
    cands = []
    for seps in itertools.islice(itertools.product(*opts), 4096):
        junk = ""
        for n, (kk, vv) in enumerate(post):
            junk += (seps[n - 1] if n else "") + f"{kk}:{vv}"
        for tailtxt in [D, " ]" + D, "," + D, ""]:
            cands.append((tailtxt, head + absorbed + junk + tailtxt))
    return cands


def invert_plain(args):
    """비식별자 키만 있는 모양: 관찰 항목을 그대로 표준 직렬화하되, 문자열이 아닌 값은 맨 값으로 쓴다 (키에 낀 따옴표 등이 그대로 원문에 있었다고 가정)."""
    return [("plain", ",".join(f"{k}:{fmt(v)}" for k, v in args.items()))]


def try_repro(case):
    args, tool = case["args"] or {}, case["tool"]
    shape = classify(args)
    res = dict(dataset=case["dataset"], bundle=case["bundle"], task=case["task"], repo=case["repo"], step=case["step"],
               tool=tool, shape=shape, exact=False, hypothesis=None, closer=None, variant=None, control_fixed=None,
               skeleton=None)
    if shape == "a":
        res["closer"] = CLOSER_NAME[closer_of(args)]
        for variant, body in invert_absorb(args):
            if parse(tool, body) == args:
                res.update(exact=True, hypothesis="H1", variant=variant,
                           skeleton=re.sub(r"[A-Za-z0-9_]+", "w", body)[:240])
                # 대조: 같은 원문에서 틀린 닫는 문자만 <|"|> 로 고치면 찌꺼기 없이 정상 인수 (깨진 모양이 닫는 문자 하나 때문임)
                ok = [(kk, vv) for kk, vv in args.items() if isinstance(vv, str) and TAIL.search(vv)][0]
                m = TAIL.search(ok[1])
                fixed_v = ok[1][: m.start()]
                # 흡수된 키(nk)의 값은 알 수 없으므로 합성 값 'v' 사용
                ctrl = ",".join(f"{kk}:{fmt(vv)}" for kk, vv in args.items() if kk == ok[0] or True and False)
                fixed_body = f"{ok[0]}:{D}{fixed_v}{D},{m.group(2)}:{D}v{D}"
                pc = parse(tool, fixed_body)
                res["control_fixed"] = bool(pc) and set(pc) == {ok[0], m.group(2)}
                break
    else:
        for variant, body in invert_plain(args):
            if parse(tool, body) == args:
                res.update(exact=True, hypothesis="H1k" if shape == "b" else "?", variant=variant,
                           skeleton=re.sub(r"[A-Za-z0-9_]+", "w", body)[:240])
    return res


# ---------------------------------------------------------------- 가설 대조 (지어낸 문자열만)
SPECIALS = {
    "comma": "a, b", "colon": "k: v", "comma+key": "a,b_key:c", "brace": "x{y}z", "close brace": "x}y", "dquote": 'say "hi"',
    "squote": "it's", "backtick": "`code`", "fence": "```py\nx\n```", "newline": "l1\nl2\n", "angle": "<b>x</b>",
    "lt-pipe": "a<|b", "bracket": "[1, 2]", "json": '{"a": 1, "b": [2]}', "tail-like": "x`,next_key:", "tail-like-dq": 'x",next_key:',
    "toolcall-end-text": "x}<tool_call|>y", "delim-text": 'x<|"|>y', "empty": "", "backslash": "a\\nb\\\\c", "hash-comment": "# c: d, e",
}


def fuzz_h2():
    """H2: 정상 구분자로 감싼 값 안의 특정 문자열을 파서가 경계로 오인하는가. 왕복(parse(serialize(x)) == x) 검사."""
    rows = []
    for name, s in SPECIALS.items():
        for pos in ("only", "first", "middle", "last"):
            a, b = "pre_val", "post_val"
            if pos == "only":
                args = {"a": s}
            elif pos == "first":
                args = {"a": s, "b": b}
            elif pos == "middle":
                args = {"a": a, "b": s, "c": b}
            else:
                args = {"a": a, "b": s}
            body = ",".join(f"{k}:{fmt(v)}" for k, v in args.items())
            got = parse("f", body)
            rows.append((name, pos, got == args))
    bad = sorted({n for n, _, ok in rows if not ok})
    return dict(total=len(rows), ok=sum(ok for *_, ok in rows), broken_specials=bad)


def fuzz_h3():
    """H3: 길이·여러 줄은 직렬화 왕복에 영향을 주는가 (정상 구분자 기준)."""
    res = []
    for n in (10, 100, 1000, 5000, 20000):
        for ml in (False, True):
            s = ("line of invented text, key: value; x[1]\n" if ml else "invented text, key: value; x[1] ") * (n // 40 + 1)
            args = {"p": "q", "a": s, "z": s[::-1]}
            res.append((n, ml, parse("f", ",".join(f"{k}:{fmt(v)}" for k, v in args.items())) == args))
    return dict(total=len(res), ok=sum(r[2] for r in res))


def synth_examples():
    """지어낸 문자열로 만든 최소 재현 (모양별). 원문 -> 실제 파서 결과."""
    ex = {}
    ex["A1_backtick_closer_skill"] = f"args:[{D}a.py:1-5{D}],file_path:{D}scripts/tool.py`,skill_name:{D}my_skill{D}"
    ex["A2_backtick_closer_edit"] = (f"filepath:{D}pkg/mod.py{D},new_string:{D}class Foo:\n    a: int\n    b: List[int] = []{'`'},old_string:"
                                     f"{D}class Foo:\n    a: int\n{D}")
    ex["A3_dquote_closer"] = f'filepath:{D}pkg/mod.py{D},new_string:{D}x = 1\n"' + f',old_string:{D}x = 0\n{D}'
    ex["A4_squote_closer"] = f"content:{D}print(1)\n'" + f",filepath:{D}t.py{D}"
    ex["B1_key_stray_quote"] = f'filepath:{D}pkg/mod.py{D},start_line":10,end_line":20'
    ex["Z_control_proper"] = f"filepath:{D}pkg/mod.py{D},new_string:{D}x = 1\n{D},old_string:{D}x = 0\n{D}"
    ex["Z_control_stripped_delims_H5"] = "filepath:pkg/mod.py,new_string:x = 1,old_string:x = 0"
    return {k: dict(raw=wrap("edit_file", v), parsed=parse("edit_file", v)) for k, v in ex.items()}


def fuzz_h4():
    """H4: 추론 채널과 도구 호출. 서빙 경로(비스트리밍): reasoning parser -> tool parser (실제 파일)."""
    call = f"<|tool_call>call:f{{a:{D}x`,b:{D}{D}c{D}}}<tool_call|>"
    out = {}
    for name, raw in {
        "closed_then_call": "<|channel>thought\nplan: a, b: c<channel|>" + call,
        "call_inside_thought_no_close(MRE)": "<|channel>thought\nplan" + call,
        "call_inside_thought_then_close": "<|channel>thought\nplan" + call + "<channel|>",
        "no_thought_call": call,
    }.items():
        r, c, calls = shim.serve_pipeline(raw)
        out[name] = dict(reasoning_len=len(r or ""), tool_calls=calls, content=c if c is None else c[:40])
    return out


def fuzz_h5():
    """H5 대조: skip_special_tokens=True 였다면(구분자가 사라짐) 어떤 모양이 되는가."""
    return parse("edit_file", "filepath:pkg/mod.py,new_string:x = 1,old_string:x = 0")


# ---------------------------------------------------------------- H3 실데이터 통계
def h3_stats():
    """깨진 호출 vs 정상 호출의 값 길이·여러 줄 분포 (문자열 인수 2개 이상인 edit/write/run_skill_script 호출만)."""
    broken_keys = set()
    for r in map(json.loads, open(os.path.join(ROOT, "data/argtrace/cases.jsonl"))):
        broken_keys.add((r["trace"], r["step"], r["call_idx"]))
    stat = collections.defaultdict(lambda: collections.Counter())
    for ds, dirs in collect.SOURCES.items():
        for d in dirs:
            import glob
            for p in glob.glob(os.path.join(d, "trace_*.json")):
                for i, s in enumerate(json.load(open(p, encoding="utf-8")).get("steps", [])):
                    for j, tc in enumerate(s.get("tool_calls") or []):
                        if tc.get("function_name") not in ("edit_file", "write_file", "run_skill_script"):
                            continue
                        a = tc.get("arguments") or {}
                        strs = [v for v in a.values() if isinstance(v, str)]
                        if len(strs) < 2:
                            continue
                        ml = any("\n" in v for v in strs)
                        mx = max(len(v) for v in strs)
                        b = "len<200" if mx < 200 else ("len<1000" if mx < 1000 else "len>=1000")
                        key = f"{'multiline' if ml else 'single'}|{b}"
                        stat[ds][(key, (p, i, j) in broken_keys)] += 1
    out = {}
    for ds, c in stat.items():
        keys = sorted({k for k, _ in c})
        out[ds] = {k: dict(broken=c[(k, True)], healthy=c[(k, False)]) for k in keys}
    return out


def main():
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "data/argtrace/cases.jsonl"))]
    results = [try_repro(r) for r in rows]
    # 에피소드: 같은 (번들, 과제)에서 직전 사례와 인수가 같으면 같은 실수의 반복으로 보고 한 번만 센다
    prev = {}
    for r, c in zip(results, rows):
        k = (c["bundle"], c["task"])
        r["episode"] = prev.get(k) != json.dumps(c["args"], sort_keys=True)
        prev[k] = json.dumps(c["args"], sort_keys=True)
    # 중복 호출(같은 인수 반복)도 건수에 포함한다 — 집계 기준과 동일
    out = os.path.join(ROOT, "data/argtrace/repro_results.jsonl")
    with open(out, "w") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def table(sub):
        t = dict(n=len(sub), exact=sum(r["exact"] for r in sub), episodes=sum(r["episode"] for r in sub),
                 episodes_exact=sum(r["episode"] and r["exact"] for r in sub), shape=dict(collections.Counter(r["shape"] for r in sub)),
                 by_tool=dict(collections.Counter(r["tool"] for r in sub)), by_repo=dict(collections.Counter(r["repo"] for r in sub)),
                 closer=dict(collections.Counter(r["closer"] for r in sub if r["shape"] == "a")),
                 hypothesis=dict(collections.Counter(r["hypothesis"] for r in sub if r["exact"])),
                 control_fixed=dict(collections.Counter(r["control_fixed"] for r in sub if r["shape"] == "a")),
                 unmatched=[(r["task"], r["step"], r["tool"], r["shape"]) for r in sub if not r["exact"]])
        t["shape_tool"] = {f"{s}|{tl}": c for (s, tl), c in collections.Counter((r["shape"], r["tool"]) for r in sub).items()}
        t["shape_repo"] = {f"{s}|{rp}": c for (s, rp), c in collections.Counter((r["shape"], r["repo"]) for r in sub).items()}
        return t

    summ = {}
    summ["v16"] = table([r for r in results if r["dataset"] == "v16"])
    summ["v17"] = table([r for r in results if r["dataset"] == "v17"])
    summ["v16+v17"] = table([r for r in results if r["dataset"] in ("v16", "v17")])
    ab = [r for r in results if r["dataset"] == "abv2"]
    summ["abv2_all"] = table(ab)
    rows_ab = [r for r in rows if r["dataset"] == "abv2"]
    rows_ab_missing = [i for i, r in enumerate(rows_ab) if r["missing_param"]]
    rnd = random.Random(0)
    pick = sorted(rnd.sample(rows_ab_missing, 30))
    summ["abv2_seed0_30"] = table([ab[i] for i in pick])
    summ["abv2_missing_param_126"] = table([ab[i] for i in rows_ab_missing])
    summ["H2_fuzz"] = fuzz_h2()
    summ["H3_fuzz"] = fuzz_h3()
    summ["H3_real"] = h3_stats()
    summ["H4_pipeline"] = fuzz_h4()
    summ["H5_stripped_delims"] = fuzz_h5()
    summ["synthetic_examples"] = synth_examples()
    json.dump(summ, open(os.path.join(ROOT, "data/argtrace/repro_summary.json"), "w"), ensure_ascii=False, indent=1)
    for k in ["v16", "v17", "v16+v17", "abv2_all", "abv2_missing_param_126", "abv2_seed0_30"]:
        t = summ[k]
        print(k, "n", t["n"], "exact", t["exact"], "shape", t["shape"], "closer", t["closer"], "ctrl", t["control_fixed"], "unmatched", t["unmatched"][:6])
    print("H2", summ["H2_fuzz"]); print("H3f", summ["H3_fuzz"]); print("H5", summ["H5_stripped_delims"])
    print("H4", json.dumps(summ["H4_pipeline"], ensure_ascii=False))
    print("H3real", json.dumps(summ["H3_real"]))


if __name__ == "__main__":
    main()
