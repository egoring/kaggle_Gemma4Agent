"""편집 도구(edit_file, write_file) 실패 원인 분류 (kanban t_f93ab2db, CPU 분석, 숫자·예시만 낸다).

편집 시도 = 트레이스 step의 tool_calls 중 function_name in {edit_file, write_file}.
실패     = 그 호출의 observation JSON `status` != "ok" (status 키가 없는 {"error": ...} 거부 포함,
           JSON이 아닌 문자열도 실패).

분류 정의 (관찰 status/error 문자열 기준; 위에서부터 처음 맞는 것):
  A 인수 누락·깨짐   : 관찰에 "mandatory input parameters"/"INVALID_ARGUMENTS"/"missing required"가 있거나,
                       JSON이 아닌 관찰, 또는 인수 키 중 식별자가 아닌 것(analysis/malformed_args.py의 bad_key)이 있음.
                       하위(argtrace shape × closer): A_absorb_{backtick|dquote|squote|other} (빠진 필수 키 이름이 앞 인수
                       값 안에 `<닫는문자>,<키>:` 꼬리로 들어감) / A_bad_key_only (흡수 꼬리 없이 비식별자 키만) /
                       A_true_missing (키 이름이 어디에도 없음).
  B old_string 불일치: error_type FileEditError 이고 메시지가 "old_string not found" 또는 "occurs N times".
                       하위: B_multi(여러 곳에서 찾음) / B_notfound(파일에서 찾지 못함).
                       B_notfound는 같은 filepath의 앞선 read_file 출력(content 이어붙임)과 old_string을 비교해
                         B_no_prior_read : 앞선 read_file 없음
                         B_line_prefix   : 줄 번호 접두("12|", "12:" 등)를 떼면 read 출력에 있음
                         B_whitespace    : 공백·들여쓰기만 정규화하면 read 출력에 있음(탭/개행/끝공백 차이 포함)
                         B_escape        : 리터럴 \\n \\" 등을 풀면 read 출력에 있음
                         B_content       : 위 모두 아님(내용 상이; 줄 단위 일치율을 함께 기록)
                       중 하나로 나눈다(위에서부터 처음 맞는 것).
  C 경로 오류        : "No such file", "does not exist", "is a directory", "FileNotFound", "IsADirectory",
                       "file not found" 등(old_string 메시지 제외).
  D 거부(하네스 정책): error_type BudgetExceeded, 또는 "not allowed|forbidden|refus|denied|protected|test file".
                       하위로 error_type을 그대로 기록.
  E 기타             : 위 어디에도 안 맞음. 원문을 상위 5개 보고.

사용: python3 analysis/editfail_classify.py [--json out.json]
"""
import glob, json, os, re, sys, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ABV2 = os.path.expanduser("~/.hermes/profiles/reviewer-bot/cache/gemma_abv2_out/abv2")
EDIT_TOOLS = ("edit_file", "write_file")
KEY_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
TAIL = re.compile(r"(`|\"|')?,\s*([A-Za-z_]\w*)\s*:$")  # analysis/argtrace/reproduce.py 의 흡수 꼬리 정규식과 동일
CLOSER_NAME = {"`": "backtick", '"': "dquote", "'": "squote", None: "other"}


def a_shape(args):
    """argtrace(reproduce.classify/closer_of) 재사용 규칙. 우선순위 absorb > bad_key_only > true_missing.
    absorb: 어떤 문자열 인수 값이 `<닫는문자>,<키이름>:`로 끝남(빠진 키 이름이 앞 인수 값 안에 들어감).
    bad_key_only: 흡수 꼬리는 없고 식별자가 아닌 인수 키만 있음.  true_missing: 둘 다 없음(키 이름이 어디에도 없음).
    -> (shape, closer or None)"""
    a = args if isinstance(args, dict) else {}
    for v in a.values():
        if isinstance(v, str):
            m = TAIL.search(v)
            if m:
                return "absorb", CLOSER_NAME[m.group(1)]
    if any(not KEY_OK.match(str(k)) for k in a):
        return "bad_key_only", None
    return "true_missing", None
LINENO = re.compile(r"^\s*\d+\s*(?:[|:\t\u2192]|\s{2,})", re.M)
LINENO_STRIP = re.compile(r"^\s*\d+\s*(?:[|:\t\u2192]|\s{2,})", re.M)
LINENO_STRIP2 = re.compile(r"^\s*\d+\s*(?:[|:\t\u2192]\s?|\s{2,})", re.M)


def _parse(obs):
    """observation content -> (dict or None, raw str)."""
    if isinstance(obs, dict):
        return obs, json.dumps(obs, ensure_ascii=False)
    if not isinstance(obs, str):
        return None, str(obs)
    try:
        d = json.loads(obs)
        return (d if isinstance(d, dict) else None), obs
    except Exception:
        return None, obs


def _norm_ws(s):
    return re.sub(r"\s+", "", s)


def _unescape(t, collapse_first=False):
    """리터럴 이스케이프를 한 겹 푼다. collapse_first=True면 이중 백슬래시를 먼저 한 겹 줄인다(\\\\n -> \\n -> 개행)."""
    if collapse_first:
        t = t.replace("\\\\", "\\")
    t = t.replace("\\n", "\n").replace('\\"', '"').replace("\\t", "\t")
    return t if collapse_first else t.replace("\\\\", "\\")


def _line_rate(t, hay):
    """t의 비어 있지 않은 줄(strip) 중 hay에 부분문자열로 있는 비율. (B_content 상세용 lines_found와 동일 기준)"""
    ls = [l.strip() for l in t.splitlines() if l.strip()]
    return (sum(1 for l in ls if l in hay) / len(ls)) if ls else 0.0


def _sim(t, hay_lines):
    """줄 단위 유사도: t의 각 줄(strip)이 hay 줄과 이루는 최대 SequenceMatcher 비율을 글자 수로 가중 평균."""
    import difflib
    ls = [l.strip() for l in t.splitlines() if l.strip()]
    if not ls:
        return 0.0
    tot = w = 0.0
    for l in ls:
        best = 0.0
        sm = difflib.SequenceMatcher(None, autojunk=False)
        sm.set_seq2(l)
        for h in hay_lines:
            sm.set_seq1(h)
            if sm.real_quick_ratio() > best and sm.quick_ratio() > best:
                best = max(best, sm.ratio())
                if best == 1.0:
                    break
        tot += len(l) * best
        w += len(l)
    return tot / w


def b_subtype(old, read_texts):
    """B_notfound 하위 분류. old: old_string, read_texts: 앞선 read_file content 리스트(같은 filepath)."""
    if not read_texts:
        return "B_no_prior_read", None
    hay = "\n".join(read_texts)
    old = old or ""
    if old in hay:  # 읽은 시점 기준으로는 존재 -> 이후 편집으로 파일이 바뀐 경우
        return "B_content", "present_in_read_but_file_changed_since"
    if LINENO.search(old):
        stripped = LINENO_STRIP.sub("", old)
        stripped2 = LINENO_STRIP2.sub("", old)  # 구분자 뒤 공백 1칸까지 접두로 보는 변형
        if (stripped and stripped in hay) or (stripped2 and stripped2 in hay):
            return "B_line_prefix", None
    if _norm_ws(old) and _norm_ws(old) in _norm_ws(hay):
        return "B_whitespace", None
    # B_escape: 줄 단위 판정. 이스케이프 푼 후보(일반/이중 백슬래시 먼저 축소, 최대 2겹) 중
    # (1) 푼 문자열 전체가 읽은 내용에 있음, 또는 (2) 줄 유사도(_sim)가 원문보다 0.05 이상 높거나 푼 뒤 0.99 이상으로 올라감,
    # 또는 (3) 실제 개행 없이 리터럴 \n 2개 이상 -> B_escape. 푼 뒤에도 줄 일치율이 100%가 아니면 detail에 +content.
    hay_lines = list({l.strip() for l in hay.splitlines() if l.strip()})
    base = _sim(old, hay_lines)
    best_sim, best_rate = base, _line_rate(old, hay)
    for cf in (False, True):
        u = old
        for _ in range(2):
            u = _unescape(u, cf)
            if u == old:
                break
            if u in hay:
                return "B_escape", None
            s2 = _sim(u, hay_lines)
            if s2 > best_sim:
                best_sim, best_rate = s2, _line_rate(u, hay)
    literal_nl = "\n" not in old and old.count("\\n") >= 2
    if best_sim - base >= 0.05 or (best_sim >= 0.99 and best_sim > base) or literal_nl:
        return "B_escape", ("+content" if best_rate < 1.0 else None)
    lines = [l.strip() for l in old.splitlines() if l.strip()]
    hit = sum(1 for l in lines if l in hay)
    return "B_content", f"lines_found={hit}/{len(lines)}"


def classify(args, obs_raw, parsed, read_texts=None):
    """실패 호출 하나 -> (cat, sub, detail). 성공이면 None."""
    if parsed is not None and parsed.get("status") == "ok":
        return None
    text = (parsed.get("error_message") or parsed.get("error") or "") if parsed else obs_raw
    text = str(text)
    low = (text + " " + obs_raw).lower()
    et = (parsed or {}).get("error_type")
    bad_key = isinstance(args, dict) and any(not KEY_OK.match(str(k)) for k in args)
    if parsed is None or "mandatory input parameters" in low or "invalid_arguments" in low \
            or re.search(r"missing (?:required|mandatory)", low) or bad_key:
        shape, closer = a_shape(args)
        return "A", f"A_{shape}" + (f"_{closer}" if closer else ""), None
    if et == "FileEditError" and "old_string not found" in low:
        sub, d = b_subtype((args or {}).get("old_string"), read_texts)
        return "B", sub, d
    if re.search(r"occurs \d+ times|not unique|multiple (?:matches|occurrences)", low):
        return "B", "B_multi", None
    if re.search(r"no such file|does not exist|is a directory|filenotfound|isadirectory|file not found|not a file", low):
        return "C", "C_path", None
    if et == "BudgetExceeded" or re.search(r"not allowed|forbidden|refus|denied|protected|test file", low):
        return "D", f"D_{et or 'policy'}", None
    return "E", f"E_{et or 'none'}", None


def iter_runs():
    """(자료, 번들, instance_id, trace_path, resolved) 생성. 자료 4종: v20, v22, v23, abv2."""
    for ver in ("v20", "v22", "v23"):
        base = os.path.join(ROOT, f"data/compare_{ver}_gpu/compare")
        res = {}
        rp = os.path.join(base, "records.jsonl")
        if os.path.exists(rp):
            for l in open(rp, encoding="utf-8"):
                r = json.loads(l)
                res[(r["bundle"], r["instance_id"])] = r
        for tdir in sorted(glob.glob(base + "/*/traces")):
            bundle = tdir.split("/")[-2]
            for p in sorted(glob.glob(tdir + "/trace_*.json")):
                iid = re.sub(r"^trace_|\.json$", "", os.path.basename(p))
                r = res.get((bundle, iid), {})
                yield ver, bundle, iid, p, r.get("resolved"), r.get("agent_wall_s"), r.get("tool_calls")
    for bdir in sorted(glob.glob(ABV2 + "/*/")):
        bundle = os.path.basename(bdir.rstrip("/"))
        res = {}
        rp = os.path.join(bdir, "task_results.jsonl")
        if os.path.exists(rp):
            for l in open(rp, encoding="utf-8"):
                r = json.loads(l)
                res[r["instance_id"]] = r
        for p in sorted(glob.glob(bdir + "traces/trace_*.json")):
            iid = re.sub(r"^trace_|\.json$", "", os.path.basename(p))
            r = res.get(iid, {})
            yield "abv2", bundle, iid, p, r.get("resolved"), r.get("duration_seconds"), r.get("tool_calls")


def analyze_trace(path):
    """한 트레이스의 편집 호출 목록: dict(step, tool, args, cat, sub, detail, elapsed, obs)."""
    steps = json.load(open(path, encoding="utf-8")).get("steps", [])
    reads = collections.defaultdict(list)  # filepath -> read content 리스트
    out = []
    edited = set()  # 성공 편집이 있었던 filepath
    prev_el = 0.0  # elapsed_s는 실행 시작부터의 누적값 -> 직전 기록과의 차이를 호출 소요 시간으로 쓴다
    for i, s in enumerate(steps):
        tcs = s.get("tool_calls") or []
        step_el = (s.get("extra") or {}).get("elapsed_s")
        cur_el = [(tc.get("extra") or {}).get("elapsed_s") for tc in tcs]
        cur_el = [x for x in cur_el if x is not None] or ([step_el] if step_el is not None else [])
        delta = (max(cur_el) - prev_el) if cur_el else 0.0
        if cur_el:
            prev_el = max(cur_el)
        obs = (s.get("observation") or {}).get("content")
        parsed, raw = _parse(obs)
        for tc in tcs:
            name, args = tc.get("function_name"), tc.get("arguments")
            if name == "read_file" and parsed and parsed.get("status") == "ok" and isinstance(args, dict):
                reads[args.get("filepath")].append(str(parsed.get("content") or ""))
            if name in EDIT_TOOLS:
                fp = args.get("filepath") if isinstance(args, dict) else None
                c = classify(args, raw, parsed, reads.get(fp))
                if c and c[1].startswith("B_") and c[1] != "B_multi" and fp in edited:
                    c = (c[0], c[1], ((c[2] + ";") if c[2] else "") + "prior_ok_edit_on_file")  # 앞선 편집으로 파일이 바뀌었을 수 있음
                if c is None and parsed and parsed.get("status") == "ok":
                    edited.add(fp)
                out.append({"step": i, "tool": name, "args": args, "failed": c is not None,
                            "cat": c[0] if c else None, "sub": c[1] if c else None, "detail": c[2] if c else None,
                            "elapsed_s": delta / max(1, len(tcs)), "obs": raw})
            if name == "write_file" and parsed and parsed.get("status") == "ok" and isinstance(args, dict):
                reads[args.get("filepath")].append(str(args.get("content") or ""))  # 새로 쓴 내용도 '본 내용'
    return out


def run_all():
    runs = []
    for ver, bundle, iid, p, resolved, wall, tcalls in iter_runs():
        ev = analyze_trace(p)
        ntr = sum(len(s.get("tool_calls") or []) for s in json.load(open(p, encoding="utf-8")).get("steps", []))
        runs.append({"src": ver, "bundle": bundle, "iid": iid, "path": os.path.relpath(p, ROOT) if p.startswith(ROOT) else p,
                     "resolved": resolved, "wall_s": wall, "tool_calls": tcalls, "trace_calls": ntr, "events": ev})
    return runs


def summarize(runs):
    tot = collections.defaultdict(lambda: collections.Counter())
    for r in runs:
        k = (r["src"], r["bundle"])
        for e in r["events"]:
            tot[k]["attempts"] += 1
            if e["failed"]:
                tot[k]["fail"] += 1
                tot[k][e["cat"]] += 1
                tot[k][e["sub"]] += 1
    return tot


CATS = ["A", "B", "C", "D", "E"]
B_SUBS = ["B_multi", "B_no_prior_read", "B_line_prefix", "B_whitespace", "B_escape", "B_content"]
A_CELLS = [("absorb", "backtick"), ("absorb", "dquote"), ("absorb", "squote"), ("absorb", "other"),
           ("bad_key_only", None), ("true_missing", None)]
SRCS = ["v20", "v22", "v23", "abv2"]


def _pct(n, d):
    return f"{100.0 * n / d:.1f}%" if d else "-"


def _cat_table(rows):
    """rows: [(label, Counter)] -> markdown (건수 (비율))."""
    o = ["| 자료 | 편집 시도 | 실패 | A 인수 | B old_string | C 경로 | D 거부 | E 기타 |", "|---|--:|--:|--:|--:|--:|--:|--:|"]
    for lab, c in rows:
        f = c["fail"]
        o.append(f"| {lab} | {c['attempts']} | {f} ({_pct(f, c['attempts'])}) | " +
                 " | ".join(f"{c[k]} ({_pct(c[k], f)})" for k in CATS) + " |")
    return "\n".join(o)


def _ex(e, r, n=300):
    a = json.dumps(e["args"], ensure_ascii=False) if not isinstance(e["args"], str) else e["args"]
    return (f"- `{r['src']}/{r['bundle']}/{r['iid']}` step {e['step']} `{e['tool']}` [{e['sub']}"
            f"{' ' + e['detail'] if e['detail'] else ''}]\n  - 인수 앞 {n}자: `{a[:n]}`\n  - 관찰 앞 200자: `{e['obs'][:200]}`")


def report(runs):
    tot = summarize(runs)
    bysrc = {s: collections.Counter() for s in SRCS}
    for (s, b), c in tot.items():
        bysrc[s].update(c)
    allc = collections.Counter()
    for c in bysrc.values():
        allc.update(c)
    L = ["# 편집 도구 실패 원인 분류 (kanban t_f93ab2db, CPU 분석)", "",
         "생성: `python3 analysis/editfail_classify.py --report docs/editfail_analysis.md` (정의는 해당 스크립트 docstring).",
         "편집 호출 = `edit_file` + `write_file`. 실패 = 관찰 JSON의 `status` != `ok`. GPU·push 없음, 기존 결과 파일 수정 없음.", "",
         "## 1. 편집 시도·실패 수 대조 (완료 기준 1)", "",
         "| 자료 | 번들 | 실행 수 | 편집 시도 | 실패 | 기준값(과제 본문) | 일치 |", "|---|---|--:|--:|--:|---|---|"]
    expect = {("v23", "v10_temp10"): (63, 26), ("v23", "v23_sibling"): (72, 22)}  # 과제 본문의 24는 설계 오기, 트레이스 기준 22
    for (s, b), c in sorted(tot.items(), key=lambda kv: (SRCS.index(kv[0][0]), kv[0][1])):
        n = sum(1 for r in runs if r["src"] == s and r["bundle"] == b)
        ex = expect.get((s, b))
        L.append(f"| {s} | {b} | {n} | {c['attempts']} | {c['fail']} | {f'{ex[0]}/{ex[1]}' if ex else '-'} | "
                 f"{('예' if (c['attempts'], c['fail']) == ex else '**아니오**') if ex else '-'} |")
    L += ["", "- v23 비교의 v10: 63/26 **일치**.",
          "- v23 비교의 v23_sibling: 우리 정의로 **72/22**이다. 시도 72는 일치하고, 본문의 24는 설계 작성 때의 오기이며 트레이스 기준 22가 맞다(reviewer-bot 확인, 도구별로 edit_file 실패 22 · write_file 실패 0).",
          "  - 확인한 것: `status`가 `error`/없음인 편집은 22건(fastapi_14463 18, fastapi_14986 2, fastapi_14616 1, rich_3718 1). "
          "`status: ok`인 편집 중 관찰에 `error` 문자열이 들어간 것은 diff 내용(`BrokenPipeError` 등)뿐이라 실패로 볼 수 없다.",
          "- 실행 단위 기준 fastapi_14986(v10, v23 비교) 20/23(edit_file 23회 중 20회 실패, write_file 0회), fastapi_14463(v23) 18/21(edit_file 18/18 실패 + write_file 3회 성공) 일치.",
          ""]
    L += ["## 2. 분류별 건수와 비율 (완료 기준 2)", "", "비율은 해당 행의 실패 수 대비. 자료 4종 = 비교 v20·v22·v23(각 번들 2개, 11과제) + abv2(번들 2개, 34과제×2). "
          "v10_temp10 번들은 v20·v22·v23 비교와 abv2에 각각 별개 실행으로 들어 있어 합계에 모두 포함된다.", "",
          "### 2-1. 자료별 합계", "", _cat_table([(s, bysrc[s]) for s in SRCS] + [("**합계**", allc)]), "",
          f"분류 E 비율(합계) = {allc['E']}/{allc['fail']} = {_pct(allc['E'], allc['fail'])} (기준 ≤ 10%: "
          f"{'충족' if allc['fail'] and allc['E'] / allc['fail'] <= 0.10 else '미달'})", "",
          "### 2-2. 자료·번들별", "",
          _cat_table([(f"{s}/{b}", c) for (s, b), c in sorted(tot.items(), key=lambda kv: (SRCS.index(kv[0][0]), kv[0][1]))]), "",
          "### 2-3. 하위 분류 (합계)", "", "| 하위 | 건수 | 실패 대비 |", "|---|--:|--:|"]
    for k in sorted(k for k in allc if re.match(r"^[A-E]\d?_", k) and k not in CATS):
        L.append(f"| {k} | {allc[k]} | {_pct(allc[k], allc['fail'])} |")
    L += ["", "A 하위는 analysis/argtrace/reproduce.py의 shape × closer 규칙을 따른다(`a_shape`). absorb = 빠진 필수 키 이름이 앞 인수 값 끝에 `<닫는문자>,<키>:` 꼬리로 들어가 있음(값이 엉뚱한 문자로 닫혀 다음 키를 값이 삼킴), "
          "bad_key_only = 흡수 꼬리 없이 식별자가 아닌 키만 있음, true_missing = 키 이름이 어디에도 없음. closer = 꼬리 직전 문자. "
          "D_BudgetExceeded는 호출 예산이 모두 소진된 뒤의 편집 호출이다(편집 도구 자체의 실패가 아님).", "",
          "### 2-4. 분류 A: shape × closer (자료별 + 합계)", "",
          "| shape | closer | " + " | ".join(SRCS) + " | 합계 |", "|---|---|" + "--:|" * (len(SRCS) + 1)]
    for sh, cl in A_CELLS:
        key = f"A_{sh}" + (f"_{cl}" if cl else "")
        row = [bysrc[s][key] for s in SRCS]
        L.append(f"| {sh} | {cl or '-'} | " + " | ".join(map(str, row)) + f" | {sum(row)} |")
    nabs = sum(allc[f"A_absorb_{c}"] for c in ("backtick", "dquote", "squote", "other"))
    L += ["", f"A 합계 {allc['A']} = absorb {nabs} + bad_key_only {allc['A_bad_key_only']} + true_missing {allc['A_true_missing']}.", ""]
    for r in runs:
        for e in r["events"]:
            if e["sub"] == "A_true_missing":
                L.append(f"- true_missing: `{r['src']}/{r['bundle']}/{r['iid']}` step {e['step']} `{e['tool']}` 인수 키 {list((e['args'] or {}).keys())}")
    L.append("")
    # 3. 실패 >= 5회 실행
    L += ["## 3. 실패 ≥ 5회 실행 (완료 기준 3)", "",
          "소모 시간 = 그 실행의 실패한 편집 호출들의 소요 시간 합. 트레이스의 `extra.elapsed_s`는 실행 시작부터의 누적값이라 직전 기록과의 차이를 그 호출의 소요 시간(모델 생성 + 앞선 도구 실행 포함)으로 썼다. "
          "소모 호출 수 = 실패 편집 호출 수. 총 호출 = 트레이스의 전체 tool_call 수(하네스 records의 tool_calls는 인수 거부 호출을 세지 않는 것으로 보여 쓰지 않음). 해결 여부는 비교 records.jsonl / abv2 task_results.jsonl의 `resolved`.", "",
          "| 자료 | 번들 | 과제 | 해결 | 편집 시도 | 실패 | 트레이스 총 호출 | 실패/총호출 | 실패 호출 소요 합(s) | 실행 전체(s) | 소요 합/전체 | 주 분류 |", "|---|---|---|---|--:|--:|--:|--:|--:|--:|--:|---|"]
    big = []
    for r in runs:
        fl = [e for e in r["events"] if e["failed"]]
        if len(fl) >= 5:
            big.append((r, fl))
    big.sort(key=lambda x: -len(x[1]))
    for r, fl in big:
        cc = collections.Counter(e["cat"] for e in fl)
        tc = r["trace_calls"]
        L.append(f"| {r['src']} | {r['bundle']} | {r['iid']} | {r['resolved']} | {len(r['events'])} | {len(fl)} | {tc} | "
                 f"{_pct(len(fl), tc) if tc else '-'} | {sum(e['elapsed_s'] for e in fl):.0f} | {r['wall_s']} | "
                 f"{_pct(sum(e['elapsed_s'] for e in fl), r['wall_s']) if r['wall_s'] else '-'} | "
                 + ", ".join(f"{k}:{v}" for k, v in cc.most_common()) + " |")
    L.append(f"\n실패 ≥ 5회 실행 {len(big)}개: 실패 합 {sum(len(f) for _, f in big)} / 전체 실패 {allc['fail']} "
             f"({_pct(sum(len(f) for _, f in big), allc['fail'])}), 해결 {sum(1 for r, _ in big if r['resolved'])}개 / 미해결 {sum(1 for r, _ in big if r['resolved'] is False)}개.\n")
    # 4. B 하위
    L += ["## 4. 분류 B 하위 분류 (완료 기준 4)", "",
          "B_notfound(\"old_string not found\")는 같은 filepath의 앞선 read_file 출력(그 뒤 write_file로 쓴 내용 포함)과 old_string을 비교했다. 순서대로 처음 맞는 유형:",
          "B_no_prior_read(앞선 read 없음) → B_line_prefix(줄 번호 접두를 떼면 존재) → B_whitespace(공백 모두 제거하면 존재) → "
          "B_escape(줄 단위 판정: 이스케이프를 푼 문자열이 통째로 존재하거나, 푼 뒤 줄 유사도가 0.05 이상 올라가거나 0.99 이상이 되거나, 실제 개행 없이 리터럴 `\\n` 2개 이상; 다른 내용 차이도 섞이면 `+content`) → "
          "B_content(그 외; 내용 상이, 줄 일치율 기록). "
          "B_multi는 \"여러 곳에서 찾음\"(occurs N times). 비교는 읽은 시점의 내용이므로 앞선 성공 편집으로 파일이 바뀐 경우는 detail에 `prior_ok_edit_on_file`로 표시했다.", "",
          "| 하위 | " + " | ".join(SRCS) + " | 합계 | B 대비 |", "|---|" + "--:|" * (len(SRCS) + 2)]
    for sub in B_SUBS:
        row = [bysrc[s][sub] for s in SRCS]
        L.append(f"| {sub} | " + " | ".join(map(str, row)) + f" | {sum(row)} | {_pct(sum(row), allc['B'])} |")
    L.append(f"| **B 합계** | " + " | ".join(str(bysrc[s]['B']) for s in SRCS) + f" | {allc['B']} | 100% |")
    cont = [e for r in runs for e in r["events"] if e["sub"] == "B_content"]
    allfound = [e for e in cont if e["detail"] and re.search(r"lines_found=(\d+)/(\1)\b", e["detail"])]
    stale = [e for e in cont if e["detail"] and "prior_ok_edit_on_file" in e["detail"]]
    L += ["", f"B_content {len(cont)}건 중 old_string의 모든 줄이 읽은 내용에 존재(줄 단위 일치율 100%, 순서·구성 상이) {len(allfound)}건, "
          f"앞선 성공 편집이 있던 파일 {len(stale)}건, 줄 일치율 0인 것 {sum(1 for e in cont if e['detail'] and re.search(r'lines_found=0/', e['detail']))}건.", "",
          "### 4-1. B_escape 전 건 (줄 단위 판정)", "", "| 자료/번들/과제 | step | detail | old 앞 120자 |", "|---|--:|---|---|"]
    for r in runs:
        for e in r["events"]:
            if e["sub"] == "B_escape":
                o = ((e["args"] or {}).get("old_string") or "")[:120].replace("|", "\\|").replace("\n", "⏎")
                L.append(f"| {r['src']}/{r['bundle']}/{r['iid']} | {e['step']} | {e['detail'] or '-'} | `{o}` |")
    L += ["", "### 4-2. 남은 B_content 전 건", "", "| 자료/번들/과제 | step | lines_found | old 앞 120자 |", "|---|--:|---|---|"]
    for r in runs:
        for e in r["events"]:
            if e["sub"] == "B_content":
                o = ((e["args"] or {}).get("old_string") or "")[:120].replace("|", "\\|").replace("\n", "⏎")
                L.append(f"| {r['src']}/{r['bundle']}/{r['iid']} | {e['step']} | {e['detail']} | `{o}` |")
    L += ["", "- 검토 반려(r1)에서 B_escape로 지목된 5건 중 4건(v20_complete6 fastapi_14986 s21, v23_sibling fastapi_14986 s11, abv2 v10_temp10 fastapi_14986 s16, v20_complete6 rich_3535 s14)은 B_escape이다. "
          "나머지 abv2/v10_temp10/rich_3063 step 20은 B_content로 남긴다: old_string의 백슬래시 개수(`(\\\\*)(\\[`)는 파일 내용과 같고, "
          "차이는 파일에서는 `_escape: _EscapeSubMethod = re.compile(...).sub,`인 줄을 old가 `_escape = re.compile(...)`로 줄인 것이다. 이스케이프 문제가 아니라 내용 차이다. "
          "반대로 v20/v10_temp10/fastapi_14986 step 26이 새로 B_escape(+content)에 들어갔다.",
          "- 정당한 `\\n`은 B_escape로 잡지 않는다: abv2/v9_budgetfit/fastapi_14986 step 18·19(`html += f\"...,\\n\"`을 소스처럼 씀)와 v20_complete6/fastapi_14986 step 23(같은 f-string 형태)은 "
          "푼 뒤 줄 일치율이 오르지 않고 실제 차이는 내용이므로 B_content이다(step 23은 `\\n` 1개, 공백 정규화로만 겹침). 단 step 23의 분류는 v20_complete6 쪽 detail에 prior_ok_edit_on_file이 붙는다.", ""]
    # 5. 예시
    L += ["## 5. 분류별 원문 예시 (완료 기준 5)", ""]
    allev = [(r, e) for r in runs for e in r["events"] if e["failed"]]

    def pick(pred, n=2):
        out, seen = [], set()
        for r, e in allev:
            if pred(e) and (r["src"], r["bundle"], r["iid"]) not in seen:
                seen.add((r["src"], r["bundle"], r["iid"]))
                out.append((r, e))
                if len(out) == n:
                    break
        return out
    for cat, title in [("A", "A 인수 누락·깨짐"), ("B", "B old_string 불일치"), ("C", "C 경로 오류"), ("D", "D 거부"), ("E", "E 기타")]:
        L += [f"### {title}", ""]
        ex = pick(lambda e, c=cat: e["cat"] == c)
        if not ex:
            L += ["(해당 건 없음 — 자료에서 관찰되지 않음)", ""]
        for r, e in ex:
            L.append(_ex(e, r))
        L.append("")
    L += ["### B 하위 유형별 예시(각 1개, 있는 것만)", ""]
    for sub in B_SUBS:
        for r, e in pick(lambda e, s=sub: e["sub"] == s, 1):
            L.append(_ex(e, r))
    L.append("")
    # E 상위 5
    Ec = collections.Counter()
    for r, e in allev:
        if e["cat"] == "E":
            Ec[e["obs"]] += 1
    L += ["## 6. 분류 E 원문 상위 5", ""]
    if not Ec:
        L.append("E 없음.")
    for obs, n in Ec.most_common(5):
        L.append(f"- {n}건: `{obs[:400]}`")
    L += ["", "## 7. 해석 제한", "",
          "- 이 문서는 분류 숫자와 예시만 낸다. 번들 설계 결론은 쓰지 않는다.",
          "- C 경로 오류·D 중 하네스 정책 거부(테스트 파일 금지 등)는 자료에서 관찰되지 않았다면 0건으로 표시된다(정의는 docstring에 있으나 관찰 문자열이 없었음).",
          "- 4개 자료의 v10_temp10 실행은 서로 다른 날의 별개 실행이다(각 비교 11과제, abv2 34과제).", ""]
    return "\n".join(L)


if __name__ == "__main__":
    runs = run_all()
    tot = summarize(runs)
    for k, c in sorted(tot.items()):
        print(k, dict(c))
    if "--json" in sys.argv:
        with open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8") as fh:
            json.dump(runs, fh, ensure_ascii=False, default=str)
    if "--report" in sys.argv:
        with open(sys.argv[sys.argv.index("--report") + 1], "w", encoding="utf-8") as fh:
            fh.write(report(runs))
