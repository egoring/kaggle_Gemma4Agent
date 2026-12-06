"""v18_cmdedit 조건 재생용 공용 함수 (t_4f86bc00) — 표준 라이브러리 + replay_lib 만 사용. 커널에도 그대로 내장된다.

replay_lib.py 는 기존 재생 커널(kernels/replay_argtrace, sha 712187e2)에 통째로 내장되므로 바이트를 바꾸지 않는다. 그래서 새 지표 함수는 이 모듈에 둔다.

  sample_metrics(text, required)  모델 원문 하나 -> classify_sample 판정 + C 전용 지표 (a)~(f)
  edit_attempt(call_args)         run_command 한 호출 -> 편집 시도 판정 dict
  summarize_v18(records, ...)     조건 A2/C 판정 + 사전 등록 R0'/PASS/FAIL

사전 등록(카드 t_4f86bc00 본문, 변경 금지): R0P_MIN=0.15, C_BROKEN_OVER_A2=0.5, C_NORMAL_SLACK=0.10, MISSING_TOOL_MAX=0.10,
  SYNTAX_MIN=0.80, EDIT_MIN_N=10 (편집 시도 10건 미만이면 문법 항목은 "표본 부족"으로 판정에서 뺀다).
"""
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import replay_lib as RL  # noqa: E402

R0P_MIN = 0.15
C_BROKEN_OVER_A2 = 0.5
C_NORMAL_SLACK = 0.10
MISSING_TOOL_MAX = 0.10
SYNTAX_MIN = 0.80
EDIT_MIN_N = 10
MISSING_TOOLS = ("edit_file", "write_file")      # v18 번들에 없는 도구 (c)
# 직전 재생 t_7cd16dfa 조건 A (참고용: 재생 간 변동 보고, 판정에는 쓰지 않는다)
PRIOR_A = dict(broken=dict(n_broken=18, n_call=78), normal=dict(n_broken=4, n_call=39))

# ---- 편집 시도 패턴 (d) ----
PY_WRITE = re.compile(r"""open\([^\n]*?,\s*(?:mode\s*=\s*)?["'][wax][+bt]*["']|\.write_text\(|\.write_bytes\(""")
SED_I = re.compile(r"\bsed\s+(?:-[A-Za-z]*\s+)*-i")
# 셸 리다이렉트: `>`·`>>` 뒤 파일. 2>&1, >&2, &>, >/dev/null, /tmp 아래 임시 파일은 편집으로 보지 않는다.
REDIR = re.compile(r"(?<![0-9&<>=-])>>?(?![>&=])\s*([^\s|;&<>()]+)")
HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
PY_CMD = re.compile(r"(?:^|[\s;&|(])(?:python3?(?:\.\d+)?)\b")
ASSERT_ONE = re.compile(r"assert\s+[\w.\[\]\"']+\.count\(.+?\)\s*==\s*1")


def split_heredocs(cmd):
    """셸 명령 -> (heredoc 본문을 뺀 셸 부분, [(구분자, 본문, 종결 줄 있음)]). 종결 줄은 구분자와 정확히 같은 줄(<<- 면 앞쪽 탭 허용)이다 —
    프롬프트의 들여쓴 예시를 그대로 베끼면 종결되지 않아 본문이 끝까지 이어지는데, 실제 셸에서도 그렇다."""
    lines = cmd.split("\n")
    shell, bodies, i = [], [], 0
    while i < len(lines):
        ln = lines[i]
        shell.append(ln)
        i += 1
        pending = [(m.group(1) == "-", m.group(3)) for m in HEREDOC.finditer(ln)]
        for dash, delim in pending:
            body, closed = [], False
            while i < len(lines):
                cur = lines[i]
                i += 1
                if (cur.lstrip("\t") if dash else cur) == delim:
                    closed = True
                    break
                body.append(cur)
            bodies.append((delim, "\n".join(body), closed))
    return "\n".join(shell), bodies


def blank_quotes(shell):
    """셸 부분에서 '…'·"…" 안쪽을 공백으로 비운다(길이·따옴표 문자는 유지). 따옴표 안의 `>`·`sed -i`·`tee` 가 편집으로 잡히지 않게 한다."""
    out, i, n = [], 0, len(shell)
    while i < n:
        c = shell[i]
        if c == "\\" and i + 1 < n:            # 따옴표 밖의 백슬래시 이스케이프
            out.append(c + shell[i + 1])
            i += 2
            continue
        if c in "'\"":
            j = i + 1
            while j < n and shell[j] != c:
                j += 2 if (c == '"' and shell[j] == "\\") else 1
            if j >= n:                          # 닫히지 않은 따옴표: 나머지를 그대로 둔다
                out.append(shell[i:])
                break
            out.append(c + " " * (j - i - 1) + c)
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _python_dash_c(shell):
    """`python3 -c "<코드>"` 의 코드 문자열 (없으면 None)."""
    try:
        toks = shlex.split(shell, posix=True)
    except ValueError:
        return None
    for k, t in enumerate(toks[:-1]):
        if t == "-c" and k > 0 and re.match(r"python3?(\.\d+)?$", os.path.basename(toks[k - 1])):
            return toks[k + 1]
    return None


def edit_attempt(command):
    """run_command 의 command 문자열 하나 -> dict(is_edit, kinds, py_bodies, syntax_valid, n_py_bodies, nonpython_edit, uses_replace, has_count_assert)
      is_edit: 파일에 쓰는 코드가 있다 — python 본문(heredoc 또는 -c)의 open(...,'w'|'a'|'x')·write_text·write_bytes / sed -i / 셸 `>`·`>>` 리다이렉트(/dev/null·/tmp 제외) / tee
      syntax_valid (e): 편집 시도에 python 본문이 있으면 전부 compile() 되는지. 본문이 없으면 None(셸만 쓴 편집은 검증 대상 아님).
      has_count_assert (f): 본문이 `.replace(` 를 쓰면 `assert <x>.count(<y>) == 1` 이 있는지 (replace 를 안 쓰면 None)."""
    command = command if isinstance(command, str) else ""
    shell, bodies = split_heredocs(command)
    py_bodies = []
    py_here = PY_CMD.search(shell) is not None
    for delim, body, closed in bodies:
        if py_here:
            py_bodies.append(body)
    dash_c = _python_dash_c(shell)
    if dash_c is not None:
        py_bodies.append(dash_c)
    kinds = []
    if any(PY_WRITE.search(b) for b in py_bodies):
        kinds.append("py_write")
    bshell = blank_quotes(shell)    # 따옴표 안쪽을 비운 셸: sed -i·리다이렉트·tee 검사용
    if SED_I.search(bshell):
        kinds.append("sed_i")
    for m in REDIR.finditer(bshell):
        tgt = shell[m.start(1):m.end(1)].strip("\"'")
        if tgt.startswith("/dev/") or tgt.startswith("/tmp/") or tgt.startswith("&"):
            continue
        kinds.append("redirect")
        break
    if re.search(r"\btee\b\s+(?!-a\s*/dev/null)(?!/dev/null)(?!/tmp/)\S", bshell):
        kinds.append("tee")
    # 파일 만드는 heredoc(cat > f <<EOF) 은 redirect 로 이미 잡힌다. python 본문이 없는 heredoc 도 같다.
    res = dict(is_edit=bool(kinds), kinds=kinds, n_py_bodies=len(py_bodies), syntax_valid=None, nonpython_edit=False,
               uses_replace=None, has_count_assert=None)
    if not kinds:
        return res
    if py_bodies:
        ok = True
        for b in py_bodies:
            try:
                compile(b, "<heredoc>", "exec")
            except (SyntaxError, ValueError):   # IndentationError 는 SyntaxError 하위, NUL 바이트는 ValueError
                ok = False
        res["syntax_valid"] = ok
        uses = any(".replace(" in b for b in py_bodies)
        res["uses_replace"] = uses
        if uses:
            res["has_count_assert"] = any(ASSERT_ONE.search(b) for b in py_bodies)
    else:
        res["nonpython_edit"] = True
    return res


def sample_metrics(text, required=None):
    """원문 하나 -> classify_sample 판정 dict + C 전용 지표.
    (a) has_call / tools   (b) broken (+shape, closer)   (c) missing_tool_call: edit_file·write_file 호출
    (d) edit_attempt  (e) syntax_valid  (f) count_assert — 샘플 단위(호출이 여럿이면 하나라도 / 모두)."""
    res = RL.classify_sample(text, required)
    res.update(missing_tool_call=False, missing_tools=[], edit_attempt=False, edit_kinds=[], syntax_valid=None, nonpython_edit=False,
               count_assert=None, run_command_calls=0)
    if not res["has_call"]:
        return res
    calls, _ = RL._calls_via_server_path(text)
    res["missing_tools"] = [n for n, _a in calls if n in MISSING_TOOLS]
    res["missing_tool_call"] = bool(res["missing_tools"])
    attempts = []
    for name, args in calls:
        if name == "run_command":
            res["run_command_calls"] += 1
            a = edit_attempt((args or {}).get("command"))
            if a["is_edit"]:
                attempts.append(a)
    if attempts:
        res["edit_attempt"] = True
        res["edit_kinds"] = sorted({k for a in attempts for k in a["kinds"]})
        sv = [a["syntax_valid"] for a in attempts if a["syntax_valid"] is not None]
        res["syntax_valid"] = (all(sv) if sv else None)
        res["nonpython_edit"] = any(a["nonpython_edit"] for a in attempts)
        ca = [a["has_count_assert"] for a in attempts if a["has_count_assert"] is not None]
        res["count_assert"] = (all(ca) if ca else None)
    return res


# ---------------------------------------------------------------- 요약
def _frac(num, den):
    return None if not den else num / den


def _agg_v18(rows):
    base = RL._agg(rows)
    calls = [r for r in rows if r["has_call"]]
    att = [r for r in calls if r.get("edit_attempt")]
    sv = [r for r in att if r.get("syntax_valid") is not None]
    ca = [r for r in att if r.get("count_assert") is not None]
    base.update(
        n_missing_tool=sum(bool(r.get("missing_tool_call")) for r in calls),
        missing_tool_frac=_frac(sum(bool(r.get("missing_tool_call")) for r in calls), len(calls)),
        missing_tools={t: sum(t in r.get("missing_tools", []) for r in calls) for t in MISSING_TOOLS},
        n_run_command_sample=sum(r.get("run_command_calls", 0) > 0 for r in calls),
        n_edit_attempt=len(att),
        edit_kinds={k: sum(k in r.get("edit_kinds", []) for r in att) for k in ("py_write", "sed_i", "redirect", "tee")},
        n_nonpython_edit=sum(bool(r.get("nonpython_edit")) for r in att),
        n_syntax_checked=len(sv), n_syntax_valid=sum(bool(r["syntax_valid"]) for r in sv), syntax_valid_frac=_frac(sum(bool(r["syntax_valid"]) for r in sv), len(sv)),
        n_count_assert_checked=len(ca), n_count_assert=sum(bool(r["count_assert"]) for r in ca), count_assert_frac=_frac(sum(bool(r["count_assert"]) for r in ca), len(ca)),
        n_length=sum(r.get("finish_reason") == "length" for r in rows))
    return base


def judge(records, label=""):
    """records(조건 A2·C, group 포함) -> 사전 등록 판정 dict."""
    cells = {}
    for cond in ("A2", "C"):
        for grp in ("broken", "normal"):
            cells[f"{cond}_{grp}"] = _agg_v18([r for r in records if r["cond"] == cond and r["group"] == grp])
        cells[f"{cond}_all"] = _agg_v18([r for r in records if r["cond"] == cond])
    Ab, An, Cb, Cn, Call = cells["A2_broken"], cells["A2_normal"], cells["C_broken"], cells["C_normal"], cells["C_all"]
    R0 = Ab["broken_frac"]
    out = dict(label=label, cells=cells, R0p=R0)
    if R0 is None or R0 < R0P_MIN:
        out.update(parts=None, PASS=False, FAIL=False,
                   verdict="R0' 미달: 재생으로 현상이 재현되지 않음 -> 재현 실패, 판정 불가" if R0 is not None else "판정 불가: A2 깨진 지점에서 도구 호출 0개")
        return out
    c1 = Cb["broken_frac"] is not None and Cb["broken_frac"] <= C_BROKEN_OVER_A2 * R0
    c2 = Cn["broken_frac"] is not None and An["broken_frac"] is not None and Cn["broken_frac"] <= An["broken_frac"] + C_NORMAL_SLACK
    c3 = Call["missing_tool_frac"] is not None and Call["missing_tool_frac"] <= MISSING_TOOL_MAX
    n_att, n_np, n_sc = Call["n_edit_attempt"], Call["n_nonpython_edit"], Call["n_syntax_checked"]
    if n_sc < EDIT_MIN_N:
        c4 = None      # 표본 부족(분모인 python 본문 편집 시도 < 10건): 판정에서 뺀다. sed·리다이렉트 편집은 분모가 아니라 건수에 넣지 않는다
    else:
        c4 = Call["syntax_valid_frac"] is not None and Call["syntax_valid_frac"] >= SYNTAX_MIN
    parts = dict(R0p_ge_015=True, C_broken_le_half_A2_broken=c1, C_normal_le_A2_normal_plus_010=c2, missing_tool_le_010=c3,
                 syntax_valid_ge_080=c4 if c4 is not None else f"표본 부족(python 본문 편집 시도 {n_sc}건 < {EDIT_MIN_N}; 편집 시도 전체 {n_att}건, 그중 비 python {n_np}건) — 판정에서 제외")
    ok = c1 and c2 and c3 and (c4 is not False)
    out.update(parts=parts, PASS=bool(ok), FAIL=not ok,
               verdict=("PASS: v18 을 전체 비교 실행(v10/v14/v18, 설계 §3~§4)으로 넘긴다" if ok
                        else "FAIL: v18 방향을 접고 v10/v14 반복 제출을 유지한다"))
    return out


def summarize_v18(records, sites_meta, skipped_sites=()):
    """records: 샘플 판정 dict 목록 (site_id, cond(A2|C), group 필수). sites_meta: {site_id: {group, valid, ...}}."""
    main = judge(records, "전체 15곳 (사전 등록)")
    valid_ids = {sid for sid, m in sites_meta.items() if m.get("valid")}
    sens = judge([r for r in records if r["site_id"] in valid_ids], "유효 14곳만 (b05 등 압축 지점 제외, 민감도)")
    out = dict(prereg=dict(R0P_MIN=R0P_MIN, C_BROKEN_OVER_A2=C_BROKEN_OVER_A2, C_NORMAL_SLACK=C_NORMAL_SLACK, MISSING_TOOL_MAX=MISSING_TOOL_MAX,
                           SYNTAX_MIN=SYNTAX_MIN, EDIT_MIN_N=EDIT_MIN_N), skipped_sites=list(skipped_sites), **main)
    out["sensitivity_valid_sites_only"] = {k: sens[k] for k in ("R0p", "parts", "PASS", "FAIL", "verdict", "cells")}
    out["per_site"] = {sid: {c: _agg_v18([r for r in records if r["site_id"] == sid and r["cond"] == c]) for c in ("A2", "C")} | {"group": m.get("group")}
                       for sid, m in sites_meta.items()}
    ab, an = main["cells"]["A2_broken"], main["cells"]["A2_normal"]
    out["between_replay_variation"] = dict(
        note="참고(판정 외): A2 = 이번 커널의 조건 A 재측정(시드 기준값만 다름), prior = t_7cd16dfa 조건 A (18/78, 4/39)",
        A2_broken=f"{ab['n_broken']}/{ab['n_call']}", A2_broken_frac=ab["broken_frac"], prior_A_broken="18/78", prior_A_broken_frac=18 / 78,
        A2_normal=f"{an['n_broken']}/{an['n_call']}", A2_normal_frac=an["broken_frac"], prior_A_normal="4/39", prior_A_normal_frac=4 / 39,
        diff_broken=None if ab["broken_frac"] is None else round(ab["broken_frac"] - 18 / 78, 4),
        diff_normal=None if an["broken_frac"] is None else round(an["broken_frac"] - 4 / 39, 4))
    out["incomplete"] = bool(skipped_sites)
    return out
