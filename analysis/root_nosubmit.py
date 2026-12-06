"""analysis/root_nosubmit.py : 루트 행동 분석 "submit_patch 가 없을 때 루트가 더 고치는가" (kanban t_23e70f26; CPU만, GPU·push·제출 없음).

이 스크립트는 수치와 정의만 만든다. 해석·결론은 쓰지 않는다.
입력: data/compare_{v20,v22,v23,v24,budget,v28}_gpu/compare/ 의 v10_temp10 실행 + v28_reviewtool 실행(trace/patch/records),
      data/raw/tasks.jsonl(정답 patch), data/raw/snapshots/<id>.tgz(편집 재구성용 원본 파일), results/compare_*/v4_grade_*.jsonl(해결 여부).
정답 hunk·커버리지(±60행, 파일 구분 없음 = 분모는 모든 정답 소스 hunk)는 analysis/reviewtool_summary.py 의 coverage_all 을 그대로 쓴다.
루트/reviewer 구분은 trace 의 tool_call.extra.author (docs/v28_reviewtool_check.md §5).
출력: results/root_nosubmit/*.json, docs/root_nosubmit_analysis.md
사용: python3 analysis/root_nosubmit.py [--no-doc]
"""
import difflib
import io
import json
import os
import re
import shlex
import sys
import tarfile
import collections

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import reviewtool_summary as R  # noqa: E402
import sibling_summary as S  # noqa: E402

OUT = os.path.join(ROOT, "results", "root_nosubmit")
CACHE = os.path.expanduser("~/.hermes/profiles/coder-bot/cache/scratch/rn_orig_cache")
COMPARES = [("v20", "v20_complete6"), ("v22", "v22_ctx"), ("v23", "v23_sibling"), ("v24", "v24_2bfit"), ("budget", None), ("v28", "v28_reviewtool")]
BASE, CAND = "v10_temp10", "v28_reviewtool"
EDIT_TOOLS = ("edit_file", "write_file")
MAX_CALLS = 28
TARGET_MIN_REMAIN, TARGET_MAX_S = 8, 360.0
TIME_CAP_S = 480.0
NUDGES = 3
EXPECT_V10_T = 247.0


# ---------------------------------------------------------------- trace 파싱
def obs_dict(step):
    o = step.get("observation")
    c = o.get("content") if isinstance(o, dict) else None
    if isinstance(c, str):
        try:
            c = json.loads(c)
        except ValueError:
            return None
    return c if isinstance(c, dict) else None


def parse_trace(path):
    """trace -> {calls: 루트 호출 목록(순서), rev_calls: [(step_id, ts)], ts_start, ts_end, nudges, root_ts, gaps}.
    calls[i] = {ord(1부터), step_id, name, args, obs(dict|None), counted, elapsed, ts}. reviewer 호출 자체는 calls 에 넣지 않는다(rev_calls)."""
    steps = json.load(open(path, encoding="utf-8")).get("steps", [])
    calls, rev_calls, shared = [], [], 0
    rev_edits = 0
    items = []   # (순서, author, ts)
    root_seq = []   # 루트 agent step 의 (인덱스, ts)
    nudges = 0
    first_user_seen = False
    for k, s in enumerate(steps):
        if s.get("source") == "user":
            if first_user_seen:
                nudges += 1
            first_user_seen = True
            continue
        if s.get("source") != "agent":
            continue
        sa = ((s.get("extra") or {}).get("author")) or ""
        tcs = s.get("tool_calls") or []
        od = obs_dict(s)
        non_rev = [t for t in tcs if t.get("function_name") != R.REVIEWER]
        rejected = len(non_rev) == 1 and R._rejected_obs(s)
        step_root_ts = None
        for t in tcs:
            ex = t.get("extra") or {}
            au = ex.get("author") or sa
            ts = ex.get("timestamp")
            if ts is not None:
                items.append((k, au, ts))
            if au == R.REVIEWER:
                if t.get("function_name") in EDIT_TOOLS:
                    rev_edits += 1
                continue
            step_root_ts = ts if ts is not None else step_root_ts
            if t.get("function_name") == R.REVIEWER:
                rev_calls.append({"step_id": s.get("step_id"), "ts": ts, "ord_before": len(calls)})
                continue
            name = t.get("function_name")
            counted = name not in R.UNCOUNTED_TOOLS and not (rejected and t is non_rev[0])
            this_obs = od if len(tcs) == 1 or len(non_rev) == 1 else None
            calls.append({"ord": len(calls) + 1, "step_id": s.get("step_id"), "name": name, "args": t.get("arguments") or {},
                          "obs": this_obs, "counted": counted, "remain_before": MAX_CALLS - shared, "elapsed": ex.get("elapsed_s"), "ts": ts})
            shared += int(counted)
        if not tcs:
            ts = (s.get("extra") or {}).get("timestamp")
            if ts is not None:
                items.append((k, sa, ts))
            if sa != R.REVIEWER:
                step_root_ts = ts
        # 부모 step 에 합쳐진 reviewer 내부 호출은 shared 에 더하지 않는다(루트 기준 남은 예산만 필요). 내부 호출 포함 값은 R.ref_trace 참고.
        if sa != R.REVIEWER and step_root_ts is not None and not any((t.get("extra") or {}).get("author") == R.REVIEWER for t in tcs):
            root_seq.append((k, step_root_ts))
    rev_ts = [ts for _, au, ts in items if au == R.REVIEWER]
    ts_start = ts_end = None
    if rev_ts:
        first_idx = min(k for k, au, _ in items if au == R.REVIEWER)
        prev = [ts for k, au, ts in items if au != R.REVIEWER and k <= first_idx]
        # 첫 reviewer 항목 직전 루트 타임스탬프(같은 step 의 루트 reviewer 호출 포함)
        prev_same = [ts for k, au, ts in items if au != R.REVIEWER and k < first_idx] or prev
        ts_start = max(prev_same) if prev_same else None
        ts_end = max(rev_ts)
    gaps = []
    first_rev_k = min((k for k, au, _ in items if au == R.REVIEWER), default=None)
    for (k1, t1), (k2, t2) in zip(root_seq, root_seq[1:]):
        if first_rev_k is not None and k1 < first_rev_k < k2:
            continue
        if t2 >= t1:
            gaps.append(t2 - t1)
    return {"calls": calls, "rev_calls": rev_calls, "rev_edits": rev_edits, "ts_start": ts_start, "ts_end": ts_end, "nudges": nudges, "gaps": gaps}


# ---------------------------------------------------------------- 편집 재구성
def parse_diff_hunks(diff):
    """observation 의 unified diff -> [{old_start, old_lines(맥락+삭제), new_lines(맥락+추가)}]. 오른쪽 개행 문자는 제거한다."""
    hunks, cur = [], None
    for line in (diff or "").split("\n"):
        m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
        if m:
            cur = {"old_start": int(m.group(1)), "old_count": int(m.group(2) if m.group(2) is not None else 1), "old": [], "new": []}
            hunks.append(cur)
            continue
        if cur is None or line.startswith("--- ") and not cur["old"] and not cur["new"]:
            continue
        if line.startswith("\\"):
            continue
        if line.startswith("-"):
            cur["old"].append(line[1:])
        elif line.startswith("+"):
            cur["new"].append(line[1:])
        elif line.startswith(" "):
            cur["old"].append(line[1:])
            cur["new"].append(line[1:])
    return hunks


def apply_diff(lines, diff):
    """lines(원본 줄 리스트)에 diff 의 hunk 를 차례로 적용. 위치는 old_start 근처(+누적 이동)에서 가장 가까운 완전 일치.
    반환 (새 lines, 성공 여부). 일치하는 곳이 없으면 (원본 그대로, False)."""
    hs = parse_diff_hunks(diff)
    if not hs:
        return lines, False
    out, delta = list(lines), 0
    for h in hs:
        old, new = h["old"], h["new"]
        exp = h["old_start"] - 1 + delta
        cands = [i for i in range(0, len(out) - len(old) + 1) if out[i:i + len(old)] == old] if old else [min(max(exp, 0), len(out))]
        if not cands:
            return lines, False
        pos = min(cands, key=lambda i: abs(i - exp))
        out[pos:pos + len(old)] = new
        delta += len(new) - len(old)
    return out, True


def replace_once(lines, old_string, new_string):
    """truncated diff 의 대체: old_string 이 정확히 1번 나오면 치환 (줄 리스트 <-> 문자열)."""
    text = "\n".join(lines)
    if not old_string or text.count(old_string) != 1:
        return lines, False
    return text.replace(old_string, new_string, 1).split("\n"), True


def split_lines(text):
    return text.split("\n")


class Replay:
    """루트 edit_file·write_file 호출을 순서대로 적용해 파일별 현재 내용을 만든다. originals = {경로: 원본 텍스트 | None(저장소에 없던 파일)}."""

    def __init__(self, originals):
        self.orig = {S.norm_path(p): (None if t is None else split_lines(t)) for p, t in originals.items()}
        self.cur = {p: (None if l is None else list(l)) for p, l in self.orig.items()}
        self.touched, self.failed, self.applied = set(), [], 0

    def apply(self, call):
        name, a, od = call["name"], call["args"], call["obs"]
        if name not in EDIT_TOOLS or not od or od.get("status") != "ok":
            return
        p = S.norm_path(a.get("filepath") or od.get("filepath"))
        if not p:
            return
        if p not in self.cur:
            self.orig[p] = self.cur[p] = None   # 원본 목록에 없으면 새 파일로 본다
        if name == "write_file":
            self.cur[p] = split_lines(a.get("content") or "")
            self.touched.add(p)
            self.applied += 1
            return
        if self.cur[p] is None:
            self.failed.append((call["ord"], p, "edit on nonexistent file"))
            return
        if od.get("diff") and not od.get("is_truncated"):
            new, ok = apply_diff(self.cur[p], od["diff"])
        else:
            new, ok = replace_once(self.cur[p], a.get("old_string"), a.get("new_string") or "")
        if ok:
            self.cur[p] = new
            self.touched.add(p)
            self.applied += 1
        else:
            self.failed.append((call["ord"], p, "diff apply failed"))

    def patch(self):
        """원본 대비 unified diff(맥락 3줄). 새 파일은 포함하지 않는다(저장소에 원래 있던 파일만). 줄 비교는 SequenceMatcher(autojunk=False)."""
        parts = []
        for p in sorted(self.touched):
            a, b = self.orig.get(p), self.cur.get(p)
            if a is None or b is None or a == b:
                continue
            parts.append(f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n" + "\n".join(_udiff(a, b)) + "\n")
        return "".join(parts)


def _udiff(a, b):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for g in sm.get_grouped_opcodes(3):
        i1, i2, j1, j2 = g[0][1], g[-1][2], g[0][3], g[-1][4]
        out.append(f"@@ -{i1 + 1 if i2 > i1 else i1},{i2 - i1} +{j1 + 1 if j2 > j1 else j1},{j2 - j1} @@")
        for tag, a1, a2, b1, b2 in g:
            if tag == "equal":
                out += [" " + x for x in a[a1:a2]]
            else:
                out += ["-" + x for x in a[a1:a2]] + ["+" + x for x in b[b1:b2]]
    return out


def reconstruct(originals, calls, upto_ord=None):
    """calls 중 ord <= upto_ord(None 이면 전부) 인 루트 편집으로 재구성한 패치 문자열과 Replay 객체."""
    rp = Replay(originals)
    for c in calls:
        if upto_ord is None or c["ord"] <= upto_ord:
            rp.apply(c)
    return rp.patch(), rp


# ---------------------------------------------------------------- 원본 파일(스냅샷)
def load_originals(iid, paths):
    """스냅샷 tgz 에서 paths 의 원본 텍스트를 읽는다(풀지 않고 스트림). 없으면 None. 캐시: CACHE/<iid>.json."""
    os.makedirs(CACHE, exist_ok=True)
    cp = os.path.join(CACHE, f"{iid}.json")
    have = json.load(open(cp)) if os.path.exists(cp) else {}
    need = {S.norm_path(p) for p in paths} - set(have)
    if need:
        found = {}
        with tarfile.open(os.path.join(ROOT, "data", "raw", "snapshots", f"{iid}.tgz"), "r:gz") as tf:
            for m in tf:
                n = S.norm_path(m.name)
                if n in need and m.isfile():
                    found[n] = tf.extractfile(m).read().decode("utf-8", errors="replace")
                    if len(found) == len(need):
                        break
        for p in need:
            have[p] = found.get(p)
        json.dump(have, open(cp, "w"))
    return {S.norm_path(p): have[S.norm_path(p)] for p in paths}


# ---------------------------------------------------------------- 지표
def edit_paths(calls):
    out = set()
    for c in calls:
        if c["name"] in EDIT_TOOLS:
            p = c["args"].get("filepath") or (c["obs"] or {}).get("filepath")
            if p:
                out.add(S.norm_path(p))
    return out


_REDIR = re.compile(r"(?<![0-9&>=\-])>>?(?![=&])\s*[\"']?([^\s\"'<>|;&]+)")
_SED_I = re.compile(r"\b(sed|perl)\b[^|]*?\s-[a-zA-Z]*i[a-zA-Z]*(\s|=|$)|\bsed\b[^|]*?\s--in-place")
_PY_OPEN_W = re.compile(r"open\(\s*[\"']([^\"']+)[\"']\s*,\s*[\"'][wa]")
_PY_WRITE_TEXT = re.compile(r"Path\(\s*[\"']([^\"']+)[\"']\s*\)\s*\.write_(?:text|bytes)")
_GIT_REWRITE = re.compile(r"\bgit\s+(checkout|restore|stash|reset|apply|am)\b|\bpatch\s+(-p|<)")


def shell_write_targets(cmd):
    """run_command 문자열이 파일을 쓰거나 지우는 대상 경로 목록. 대상을 알 수 없는 쓰기(git checkout/stash/apply, python 쓰기 등)는 '?' 로 넣는다.
    읽기 전용 명령(cat, sed -n, grep, git diff ...)은 빈 목록. 새 파일인지 기존 파일인지는 여기서 판단하지 않는다(existing_shell_writes 가 한다)."""
    out = []
    for seg in re.split(r"&&|\|\||;|\n|\|", cmd or ""):
        s = seg.strip()
        if not s:
            continue
        for m in _REDIR.finditer(s):
            if not m.group(1).startswith("/dev/"):
                out.append(m.group(1))
        try:
            tok = shlex.split(s)
        except ValueError:
            tok = s.split()
        if _SED_I.search(s):
            opts_done = [t for t in tok[1:] if not t.startswith("-")]
            files = opts_done[1:]   # 첫 비옵션 인자는 sed 스크립트
            out += files if files else ["?"]
        if tok and tok[0] == "tee":
            out += [t for t in tok[1:] if not t.startswith("-")] or ["?"]
        if tok and tok[0] in ("mv", "cp", "rm"):
            args = [t for t in tok[1:] if not t.startswith("-")]
            out += args if tok[0] != "cp" else args[-1:]
        found = _PY_OPEN_W.findall(s) + _PY_WRITE_TEXT.findall(s)
        out += found
        if not found and re.search(r"open\([^)]*[\"'][wa]b?[\"']\)|\.write_text\(|\.write_bytes\(", s):
            out.append("?")
        if _GIT_REWRITE.search(s):
            out.append("?")
    return out


def existing_shell_writes(calls, lo_ord, hi_ord, exists_fn):
    """ord 가 (lo_ord, hi_ord] 인 루트 run_command 중 저장소에 원래 있던 파일을 쓰는 것: [(ord, 경로, 명령 앞 80자)]. 경로 '?' 는 항상 포함."""
    res = []
    for c in calls:
        if c["name"] != "run_command" or not (lo_ord < c["ord"] <= hi_ord):
            continue
        cmd = (c["args"] or {}).get("command") or ""
        for p in shell_write_targets(cmd):
            if p == "?" or exists_fn(S.norm_path(p)):
                res.append((c["ord"], p, cmd[:80]))
    return res


def point_coverage(calls, k, originals, gold, cov_final, exists_fn, final_is_root_final=True):
    """시점 K(루트 호출 순번 <= K 까지)의 정답 hunk 커버리지와 근거.
    - 정확: K 뒤에 루트 edit_file·write_file 도, 기존 파일을 쓰는 run_command 도 없다 -> 최종 커버리지 값을 그대로 쓴다.
    - 재구성 불가: ord <= K 에 편집 적용 실패 또는 기존 파일을 쓰는 run_command 가 있다 -> 값 없음 + 사유.
    - 재구성: 그 외, edit_file·write_file 재구성 패치의 커버리지.
    final_is_root_final=False 이면(reviewer 가 편집했을 수 있는 경우) '정확' 판정을 쓰지 않는다.
    반환 {basis, cov (None 가능), reason}."""
    last = max((c["ord"] for c in calls), default=0)
    later_edit = any(c["name"] in EDIT_TOOLS and c["ord"] > k for c in calls)
    later_shell = existing_shell_writes(calls, k, last, exists_fn)
    if final_is_root_final and not later_edit and not later_shell:
        return {"basis": "정확", "cov": list(cov_final), "reason": ""}
    pat, rp = reconstruct(originals, calls, upto_ord=k)
    why = []
    fails = [f for f in rp.failed if f[0] <= k]
    if fails:
        why.append("ord<=%d 편집 적용 실패 %s" % (k, [(f[0], f[1]) for f in fails]))
    sh = existing_shell_writes(calls, 0, k, exists_fn)
    if sh:
        why.append("ord<=%d 기존 파일을 쓰는 run_command %s" % (k, [(o, p) for o, p, _ in sh]))
    if why:
        return {"basis": "재구성 불가", "cov": None, "reason": "; ".join(why)}
    return {"basis": "재구성", "cov": list(R.coverage_all(gold, pat)), "reason": ""}


def first_submit(calls):
    for c in calls:
        if c["name"] == "submit_patch":
            return c
    return None


def end_mode(has_submit, reviewer_called, time_cap, budget_hit):
    """끝난 방식. nudge 뒤 대체 채점은 기존 번들에 없는 방식이라 trace 의 두 번째 user step 수(nudges)로만 센다(0 이면 해당 없음)."""
    if reviewer_called:
        return "reviewer"
    if has_submit:
        return "submit"
    if time_cap:
        return "time_cap"
    if budget_hit == "tool":
        return "budget"
    return "other_no_submit"


def cov_str(hit_tot):
    h, t = hit_tot
    return f"{h}/{t}"


def compute_interval_stats(gaps_all):
    flat = [g for g in gaps_all]
    return (sum(flat) / len(flat)) if flat else None


def estimate_v29(rows28, interval, nudges=NUDGES, cap_literal=True):
    """v28 각 실행의 루트만 시간 + nudge*간격. 시간 상한에 걸린 실행은 cap_literal 이면 480 으로 둔다. 반환 (평균, 실행별)."""
    per = []
    for r in rows28:
        if r["time_cap"] and cap_literal:
            t = TIME_CAP_S
        else:
            t = r["root_only_s"] + nudges * interval
        per.append(t)
    return (sum(per) / len(per)), per


# ---------------------------------------------------------------- 수집
def load_v4(cmp, bundle):
    p = os.path.join(ROOT, "results", f"compare_{cmp}", f"v4_grade_{bundle}.jsonl")
    if not os.path.exists(p):
        return None
    return {j["instance_id"]: bool(j["resolved"]) for j in (json.loads(l) for l in open(p) if l.strip())}


def collect():
    import compare_summary as CS
    tasks = S.load_tasks(os.path.join(ROOT, "data", "raw", "tasks.jsonl"))
    runs = []
    for cmp, cand in COMPARES:
        base = os.path.join(ROOT, "data", f"compare_{cmp}_gpu", "compare")
        for bundle in [BASE] + ([cand] if cand == CAND else []):
            folder = os.path.join(base, bundle)
            pb = CS.per_bundle(bundle, folder)
            v4 = load_v4(cmp, bundle)
            for iid in sorted(pb["tasks"]):
                runs.append({"cmp": cmp, "bundle": bundle, "iid": iid, "folder": folder, "pb": pb["tasks"][iid], "v4": v4})
    # 원본 파일 읽기 준비
    tr = {}
    paths_by_task = collections.defaultdict(set)
    for r in runs:
        t = parse_trace(os.path.join(r["folder"], "traces", f"trace_{r['iid']}.json"))
        tr[(r["cmp"], r["bundle"], r["iid"])] = t
        paths_by_task[r["iid"]] |= edit_paths(t["calls"])
    origs = {iid: load_originals(iid, ps) for iid, ps in paths_by_task.items()}
    rows, ctx = [], {}
    for r in runs:
        key = (r["cmp"], r["bundle"], r["iid"])
        ex = make_exists(r["iid"])
        rows.append(analyze_run(r, tr[key], origs[r["iid"]], tasks[r["iid"]]["patch"], ex))
        ctx[row_id(*key)] = (origs[r["iid"]], tr[key]["calls"], tasks[r["iid"]]["patch"], ex)
    return rows, ctx


def make_exists(iid):
    """경로가 저장소 스냅샷에 원래 있던 파일인지(스냅샷 tgz 스트림 조회, 결과는 캐시)."""
    memo = {}

    def exists(p):
        if not p or p.startswith("-"):
            return False
        if p not in memo:
            memo[p] = load_originals(iid, [p])[S.norm_path(p)] is not None
        return memo[p]
    return exists


def analyze_run(r, t, originals, gold, exists_fn):
    pb = r["pb"]
    calls = t["calls"]
    final_patch = S.read_patch(r["folder"], r["iid"])
    fin = R.coverage_all(gold, final_patch)
    full_patch, rp_full = reconstruct(originals, calls)
    rec_full = R.coverage_all(gold, full_patch)
    fs = first_submit(calls)
    n_sub = sum(c["name"] == "submit_patch" for c in calls)
    src_ok = [c for c in calls if c["name"] in EDIT_TOOLS and (c["obs"] or {}).get("status") == "ok"
              and S.is_source_py(c["args"].get("filepath") or (c["obs"] or {}).get("filepath") or "")
              and originals.get(S.norm_path(c["args"].get("filepath") or (c["obs"] or {}).get("filepath") or "")) is not None]
    src_files = {S.norm_path(c["args"].get("filepath") or c["obs"].get("filepath")) for c in src_ok}
    err = str(pb.get("error") or "").lower()
    time_cap = "session timeout" in err or str(pb.get("budget_hit") or "").lower() == "time" or (pb.get("agent_s") or 0) >= TIME_CAP_S
    rev_called = bool(t["rev_calls"])
    row = {
        "cmp": r["cmp"], "bundle": r["bundle"], "iid": r["iid"], "run_id": f"{r['cmp']}:{r['bundle']}:{r['iid']}",
        "root_calls": len(calls), "root_calls_counted": sum(c["counted"] for c in calls),
        "src_edits": len(src_ok), "src_files": len(src_files),
        "edit_calls_all": sum(c["name"] in EDIT_TOOLS for c in calls),
        "submit_calls": n_sub, "reviewer_called": rev_called, "nudges": t["nudges"],
        "end_mode": end_mode(n_sub > 0, rev_called, time_cap, pb.get("budget_hit")),
        "budget_hit": pb.get("budget_hit"), "time_cap": time_cap, "agent_s": pb.get("agent_s"), "agent_error": pb.get("error"),
        "resolved": (None if r["v4"] is None or r["iid"] not in r["v4"] else r["v4"][r["iid"]]),
        "resolved_source": "없음" if r["v4"] is None else "V4 로컬 채점",
        "cov_final": list(fin), "cov_recon_full": list(rec_full),
        "recon_failed": [list(x) for x in rp_full.failed],
    }
    # 재구성 일치: 최종 패치(기존 파일 hunk)와 재구성 전체 패치의 hunk 집합·커버리지 비교
    fin_exist = S.existing_file_paths(final_patch)
    fh = {h for h in S.hunks(final_patch, src_only=False) if S.norm_path(h[0]) in fin_exist}
    rh = set(S.hunks(full_patch, src_only=False))
    row["recon_hunks_equal"] = fh == rh
    row["recon_cov_equal"] = fin == rec_full
    why = []
    if rp_full.failed:
        why.append("편집 적용 실패 %d" % len(rp_full.failed))
    touched_exist = {p for p in rp_full.touched if rp_full.orig.get(p) is not None}
    if fin_exist - touched_exist:
        why.append("최종 패치에 편집 도구로 안 만진 기존 파일 포함(셸 편집 추정): %s" % sorted(fin_exist - touched_exist))
    if touched_exist - fin_exist:
        why.append("재구성에만 있는 기존 파일: %s" % sorted(touched_exist - fin_exist))
    if not why and fh != rh:
        why.append("hunk 경계 차이(difflib vs git)")
    row["recon_mismatch_reason"] = "; ".join(why)
    # 시점
    if fs:
        pc = point_coverage(calls, fs["ord"] - 1, originals, gold, fin, exists_fn)
        # 정확: submit 뒤 루트 편집이 없어 최종 = 시점. 같은 호출 순번(첫 submit 직전)의 값.
        row["first_submit"] = {"ord": fs["ord"], "elapsed_s": fs["elapsed"], "remain_budget": fs["remain_before"],
                              "cov_point": pc["cov"], "basis": pc["basis"], "reason": pc["reason"]}
        row["delta_after_first_submit_official"] = (fin[0] - pc["cov"][0]) if pc["cov"] is not None else None
    else:
        row["first_submit"] = None
    if rev_called:
        rc = t["rev_calls"][0]
        k = rc["ord_before"]
        pc = point_coverage(calls, k, originals, gold, fin, exists_fn, final_is_root_final=(t["rev_edits"] == 0))
        row["first_reviewer"] = {"root_calls_before": k, "cov_point": pc["cov"], "basis": pc["basis"], "reason": pc["reason"], "reviewer_edit_calls": t["rev_edits"]}
    else:
        row["first_reviewer"] = None
    # 시간
    span = 0.0
    if t["ts_start"] is not None and t["ts_end"] is not None:
        span = max(0.0, t["ts_end"] - t["ts_start"])
    row["reviewer_span_s"] = round(span, 1)
    row["root_only_s"] = round((row["agent_s"] or 0) - span, 1)
    row["_gaps"] = t["gaps"]
    row["_originals_ok"] = True
    return row


def row_id(cmp, bundle, iid):
    return f"{cmp}:{bundle}:{iid}"


# ---------------------------------------------------------------- 섹션 2: v28 을 v10 첫 submit 순번에 맞춰 본다
def v28_at_v10_ordinal(rows, ctx):
    """v28 각 실행 x 같은 과제 v10 실행(첫 submit 이 있는 것 모두): v10 의 첫 submit 이 N 번째 루트 호출이면,
    v28 루트가 N-1 번째 호출을 마친 시점(= v10 이 submit 을 내던 시점과 같은 호출 순번 직전)의 재구성 커버리지."""
    out = []
    v10 = [r for r in rows if r["bundle"] == BASE and r["first_submit"]]
    for r28 in [r for r in rows if r["bundle"] == CAND]:
        orig, calls, gold, ex = ctx[r28["run_id"]]
        for r10 in v10:
            if r10["iid"] != r28["iid"]:
                continue
            n = r10["first_submit"]["ord"]
            reached = len(calls) >= n - 1
            pc = point_coverage(calls, n - 1, orig, gold, r28["cov_final"], ex, final_is_root_final=(r28["first_reviewer"] or {}).get("reviewer_edit_calls", 0) == 0)
            out.append({"iid": r28["iid"], "v28_run": r28["run_id"], "v10_run": r10["run_id"], "v10_submit_ord": n,
                        "v28_root_calls": len(calls), "reached": reached,
                        "v28_cov_at_ord": pc["cov"], "v28_basis": pc["basis"], "v28_reason": pc["reason"], "v28_cov_final": r28["cov_final"],
                        "v10_cov_first_submit": r10["first_submit"]["cov_point"], "v10_basis": r10["first_submit"]["basis"], "v10_reason": r10["first_submit"]["reason"],
                        "v10_cov_final": r10["cov_final"]})
    return out


# ---------------------------------------------------------------- 섹션 3: 대상 집단
def target_group(rows):
    out = []
    for r in rows:
        fs = r["first_submit"]
        if r["bundle"] != BASE or not fs:
            continue
        unresolved = (r["resolved"] is False)
        cov_lt1 = r["cov_final"][1] > 0 and r["cov_final"][0] < r["cov_final"][1]
        ok = fs["remain_budget"] >= TARGET_MIN_REMAIN and fs["elapsed_s"] is not None and fs["elapsed_s"] < TARGET_MAX_S and (unresolved or cov_lt1)
        if ok:
            out.append({"run_id": r["run_id"], "iid": r["iid"], "cmp": r["cmp"], "remain_at_submit": fs["remain_budget"], "elapsed_s": round(fs["elapsed_s"], 1),
                        "resolved": r["resolved"], "cov_final": r["cov_final"]})
    return out


# ---------------------------------------------------------------- 섹션 4: 시간
def time_estimate(rows):
    r28 = [r for r in rows if r["bundle"] == CAND]
    r10_v28cmp = [r for r in rows if r["bundle"] == BASE and r["cmp"] == "v28"]
    gaps10 = [g for r in rows if r["bundle"] == BASE for g in r["_gaps"]]
    gaps28 = [g for r in r28 for g in r["_gaps"]]
    iv = compute_interval_stats(gaps10 + gaps28)
    t10 = sum(r["agent_s"] for r in r10_v28cmp) / len(r10_v28cmp)
    t28 = sum(r["agent_s"] for r in r28) / len(r28)
    res = {"inputs": {"n_v28": len(r28), "v10_same_run_mean_agent_s": round(t10, 2), "v10_expected_per_card": EXPECT_V10_T,
                      "v28_mean_agent_s": round(t28, 2), "v28_mean_reviewer_span_s": round(sum(r["reviewer_span_s"] for r in r28) / len(r28), 2),
                      "v28_mean_root_only_s": round(sum(r["root_only_s"] for r in r28) / len(r28), 2),
                      "step_interval_s": {"pooled": round(iv, 3), "v10": round(compute_interval_stats(gaps10), 3), "v28": round(compute_interval_stats(gaps28), 3),
                                          "n_gaps": [len(gaps10), len(gaps28)]},
                      "nudges_assumed": NUDGES, "time_cap_s": TIME_CAP_S,
                      "time_cap_runs": [r["run_id"] for r in r28 if r["time_cap"]],
                      "per_run": [{"run_id": r["run_id"], "agent_s": r["agent_s"], "reviewer_span_s": r["reviewer_span_s"], "root_only_s": r["root_only_s"],
                                   "time_cap": r["time_cap"]} for r in r28]},
           "ESTIMATE": True}
    sens = {}
    for n in (0, 1, 2, 3):
        m, per = estimate_v29(r28, iv, n, True)
        m2, _ = estimate_v29(r28, iv, n, False)
        sens[str(n)] = {"mean_s_cap_literal": round(m, 1), "ratio_vs_v10": round(m / t10, 3),
                        "mean_s_cap_runs_use_root_only": round(m2, 1), "ratio_alt": round(m2 / t10, 3)}
    res["v29_estimate_by_nudges"] = sens
    res["v29_estimate_main"] = {"nudges": NUDGES, "mean_s": sens[str(NUDGES)]["mean_s_cap_literal"], "ratio_vs_v10": sens[str(NUDGES)]["ratio_vs_v10"],
                                "ratio_vs_v10_expected_247": round(sens[str(NUDGES)]["mean_s_cap_literal"] / EXPECT_V10_T, 3)}
    return res


# ---------------------------------------------------------------- 섹션 5
def task_cov(rows):
    v28 = {r["iid"]: r for r in rows if r["bundle"] == CAND}
    table = []
    for iid in sorted(v28):
        v10 = {c: next((r for r in rows if r["bundle"] == BASE and r["cmp"] == c and r["iid"] == iid), None) for c in ("v23", "v24", "v28")}
        row = {"iid": iid, "core8": iid in R.CORE_TASKS, "tot": v28[iid]["cov_final"][1],
               "v10_v23": v10["v23"]["cov_final"][0], "v10_v24": v10["v24"]["cov_final"][0], "v10_v28cmp": v10["v28"]["cov_final"][0], "v28": v28[iid]["cov_final"][0]}
        row["diff_v28_minus_each_v10"] = [row["v28"] - row[k] for k in ("v10_v23", "v10_v24", "v10_v28cmp")]
        row["diff_v28_minus_v10_mean"] = round(row["v28"] - (row["v10_v23"] + row["v10_v24"] + row["v10_v28cmp"]) / 3, 2)
        table.append(row)
    sums = {}
    for name, sel in (("all11", lambda r: True), ("core8", lambda r: r["core8"])):
        sums[name] = {"tot": sum(r["tot"] for r in table if sel(r)), **{k: sum(r[k] for r in table if sel(r)) for k in ("v10_v23", "v10_v24", "v10_v28cmp", "v28")}}
    return {"table": table, "sums": sums}


def write_json(name, obj):
    os.makedirs(OUT, exist_ok=True)
    json.dump(obj, open(os.path.join(OUT, name), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main(argv):
    rows, ctx = collect()
    pub = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
    n10 = sum(r["bundle"] == BASE for r in rows)
    n28 = sum(r["bundle"] == CAND for r in rows)
    sec2 = {"v28_at_v10_ordinal": v28_at_v10_ordinal(rows, ctx)}
    sec2["recon_mismatch"] = {"hunk_set_differs": [r["run_id"] for r in pub if not r["recon_hunks_equal"]],
                              "coverage_differs": [r["run_id"] for r in pub if not r["recon_cov_equal"]],
                              "reasons": {r["run_id"]: r["recon_mismatch_reason"] for r in pub if r["recon_mismatch_reason"]}, "n_runs": len(pub)}
    tg = target_group(rows)
    tg52 = [x for x in tg if x["cmp"] != "v28"]
    te = time_estimate(rows)
    tc = task_cov(rows)
    write_json("runs.json", pub)
    write_json("timepoint_coverage.json", sec2)
    write_json("target_group.json", {"all_6_compares": tg, "excluding_v28_compare_v10": tg52, "n_all": len(tg), "n_excl_v28": len(tg52),
                                     "rule": f"v10 첫 submit 때 남은 예산 >= {TARGET_MIN_REMAIN}, 첫 submit 시각 < {TARGET_MAX_S:.0f}초, (V4 미해결 또는 최종 커버리지 < 1.0)"})
    write_json("time_estimate.json", te)
    write_json("task_coverage.json", tc)
    write_json("summary.json", {"n_v10_runs": n10, "n_v28_runs": n28, "n_rows": len(pub),
                                "n_v10_runs_excluding_v28_compare": sum(r["bundle"] == BASE and r["cmp"] != "v28" for r in rows)})
    if "--no-doc" not in argv:
        import root_nosubmit_doc as D
        D.write_doc(pub, sec2, tg, tg52, te, tc)
    print(json.dumps({"n_v10": n10, "n_v28": n28, "target_all": len(tg), "target_52": len(tg52), "est": te["v29_estimate_main"],
                      "mismatch_hunk": len(sec2["recon_mismatch"]["hunk_set_differs"]), "mismatch_cov": len(sec2["recon_mismatch"]["coverage_differs"])}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv)
