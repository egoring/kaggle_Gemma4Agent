"""abv2 순수 로직 (kanban t_a91556d8): 순서 생성, 짝 단위 스케줄러·시간 가드, 스모크 판정, 기록 행, 분류.

커널(make_abv2_kernel.py)이 이 파일을 그대로 내장해 src_abv2/abv2_lib.py 로 풀어 쓴다. 외부 의존성 없음(표준 라이브러리만) -> 로컬 pytest 와 커널이 같은 코드를 쓴다.
"""
import math
import random
import re

SEED = 20261009
BUNDLES = ("v9_budgetfit", "v10_temp10")
CLASSES = ("빈 패치", "패치 적용 실패", "테스트 실패", "시간·예산 초과", "도구 루프·형식 오류")

TOTAL_LIMIT = 5 * 3600 + 40 * 60      # 노트북 시작 기준 벽시계 상한
LOOP_DEADLINE = 5 * 3600 + 15 * 60    # 이 시각이 지나면 새 짝을 시작하지 않는다
TASK_WALL_CAP = 15 * 60               # 과제 1개(셋업+에이전트 8분+검증) 행 방지 상한
SAVE_RESERVE = 60                     # 마지막 저장 몫(총 상한에서 뺀다)
TOOL_LIMIT = 28

PARSE_ERR_RE = re.compile(r"(failed to parse|could not parse|unable to parse|JSONDecodeError|malformed (tool|function)|invalid (tool|function)[ _-]?call|unknown tool|tool call .*(error|invalid)|ValidationError)", re.I)  # 구버전: 오탐 많아 count_parse_errors 에 쓰지 않는다(참고용)
# 파싱 오류 감지 (round 1 🔴1): 마커는 adk_eval_core/ui/event_display.py·formatters 의 줄 앞 아이콘
LINE_MARKERS = ("💬", "✅", "💭", "🎯", "📋", "→", "✓", "❌", "🔧", "🐍", "📝", "✏️", "📖")
UNPARSED_CALL_RE = re.compile(r"(<\|tool_call>|<tool_call\|>|<tool_call\b|```tool_code|\bcall:[\w.\-]+\{)")
TOOL_NOT_FOUND_RE = re.compile(r"Tool '[^']+' not found")
APPLY_FAIL_RE = re.compile(r"(patch does not apply|error: patch failed|git apply.*(fail|error)|corrupt patch|hunk.*failed|Failed to apply)", re.I)
LOOP_RE = re.compile(r"(repeated|loop detected|same (tool )?call|stuck in a loop)", re.I)


# ---------------- 순서 ----------------
def make_order(task_ids, seed=SEED):
    """고정 seed 로 과제를 섞고, 과제마다 번들 순서를 반반(v9 먼저 ceil(n/2) / v10 먼저 floor(n/2))으로 정한다.
    반환: [{"pair_index", "instance_id", "first", "second"}...]. 같은 입력·seed 면 항상 같다."""
    ids = list(task_ids)
    rng = random.Random(seed)
    rng.shuffle(ids)
    n = len(ids)
    flags = [True] * ((n + 1) // 2) + [False] * (n // 2)   # True = v9 먼저
    rng.shuffle(flags)
    out = []
    for i, (iid, v9first) in enumerate(zip(ids, flags)):
        a, b = BUNDLES if v9first else BUNDLES[::-1]
        out.append({"pair_index": i, "instance_id": iid, "first": a, "second": b})
    return out


# ---------------- 분류·행 ----------------
def budget_hit(error, tool_calls, max_tool_calls=TOOL_LIMIT):
    """error 문구(하네스 agent_runner)로 tool/time/turns, 아니면 none. error 가 없어도 도구를 한도까지 썼으면 tool."""
    e = (error or "").lower()
    if "tool call budget" in e or "tool budget" in e:
        return "tool"
    if "session timeout" in e or "time budget" in e:
        return "time"
    if "turns budget" in e or "turn budget" in e:
        return "turns"
    if tool_calls is not None and max_tool_calls and tool_calls >= max_tool_calls:
        return "tool"
    return "none"


def count_parse_errors(log_text):
    """도구 호출 파싱 실패 신호만 센다(t_a91556d8 round 1 🔴1). 로그 전체 grep 은 대상 저장소의 일반 단어(ValidationError 등)와
    도구 출력·생각 미리보기까지 걸려 오탐이 많아(gold_traj 127개 중 26개) 스모크를 오탐으로 ABORT 시킬 수 있다. 세는 것은 둘뿐:
      (i)  에이전트 텍스트 줄(adk_eval_core event_display 의 '💬 ...' / '✅ Agent finished: ...')에 남은 미파싱 도구 호출 표기.
           표기는 vLLM gemma4 tool parser 의 TOOL_CALL_START/END('<|tool_call>' / '<tool_call|>', 형식 call:name{...})에서 따왔고,
           서버가 파싱 못 하면 이 토큰이 content 로 새어 나온다. 방어용으로 '<tool_call', '```tool_code' 도 센다(추정).
      (ii) ADK 의 미등록 도구 오류 "Tool '<name>' not found" (google/adk/flows/llm_flows/functions.py).
    도구 응답 줄(→ ✓ 🔧 🐍 📝 ✏️ 📖), 생각 줄(💭), 과제 프롬프트 줄(🎯), 시스템 프롬프트 줄(📋)은 (i)에서 세지 않는다.
    (ii)는 마커 없는 줄(트레이스백 등)과 ❌ 응답 줄에서만 센다. 한계: 여러 줄 미리보기는 마커가 있는 첫 줄만 본다."""
    hits = 0
    for line in (log_text or "").splitlines():
        mk = line_marker(line)
        if mk in ("💬", "✅"):
            if UNPARSED_CALL_RE.search(line):
                hits += 1
        elif mk in (None, "❌") and TOOL_NOT_FOUND_RE.search(line):
            hits += 1
    return hits


def line_marker(line):
    """event_display 가 줄 앞(타임스탬프·들여쓰기·작성자 태그 뒤)에 붙인 첫 마커 이모지. 줄 앞 60자 안에서만 찾는다."""
    head = line[:60]
    best, pos = None, None
    for m in LINE_MARKERS:
        i = head.find(m)
        if i != -1 and (pos is None or i < pos):
            best, pos = m, i
    return best


def make_record(*, instance_id, repo, bundle, order_index, pair_index, status, resolved, test_exit_code, agent_wall_s, verify_s,
                tool_calls, total_llm_calls, agent_patch_chars, error, parse_error_hits, max_tool_calls=TOOL_LIMIT, **extra):
    rec = {
        "instance_id": instance_id, "repo": repo, "bundle": bundle, "resolved": bool(resolved), "test_exit_code": test_exit_code,
        "agent_wall_s": agent_wall_s, "verify_s": verify_s, "tool_calls": tool_calls, "total_llm_calls": total_llm_calls,
        "budget_hit": budget_hit(error, tool_calls, max_tool_calls), "agent_patch_chars": agent_patch_chars, "error": error,
        "parse_error_hits": parse_error_hits, "order_index": order_index, "pair_index": pair_index, "status": status,
    }
    rec.update(extra)
    return rec


def classify_failure(rec, test_output=""):
    """해결 못 한 과제의 5분류(AGENTS §4). 우선순위: 패치 적용 실패 > 시간·예산 초과 > 도구 루프·형식 오류 > 빈 패치 > 테스트 실패.
    예산 소진으로 패치가 비었으면 근본 원인인 '시간·예산 초과'. 해결했으면 None."""
    if rec.get("resolved"):
        return None
    if APPLY_FAIL_RE.search(test_output or "") or APPLY_FAIL_RE.search(rec.get("error") or ""):
        return "패치 적용 실패"
    if rec.get("budget_hit") in ("tool", "time", "turns"):
        return "시간·예산 초과"
    if (rec.get("parse_error_hits") or 0) > 0 or LOOP_RE.search(rec.get("error") or ""):
        return "도구 루프·형식 오류"
    if not rec.get("agent_patch_chars"):
        return "빈 패치"
    return "테스트 실패"


# ---------------- 스모크 ----------------
def smoke_verdict(recs):
    """맨 앞 짝(두 번들 기록)의 스모크 중단 사유. 비면 통과. 도구 호출 파싱 오류, 도구 호출 0회, submit_patch 경로 오류, 인프라 예외."""
    reasons = []
    for r in recs:
        tag = r["bundle"]
        if (r.get("parse_error_hits") or 0) > 0:
            reasons.append(f"{tag}: parse_error_hits={r['parse_error_hits']}")
        if not r.get("tool_calls"):
            reasons.append(f"{tag}: tool_calls=0 (도구 호출이 파싱·실행되지 않음)")
        if "submit_patch" in (r.get("error") or "").lower():
            reasons.append(f"{tag}: submit_patch 경로 오류 error={r.get('error')!r}")
        if r.get("status") not in ("done",):
            reasons.append(f"{tag}: status={r.get('status')}")
    return reasons


# ---------------- 스케줄러 ----------------
def pair_complete(recs):
    """두 번들 모두 status=done 이어야 짝이 완성된 것(시간 가드로 끊기거나 예외면 불완전)."""
    return len(recs) == 2 and all(r.get("status") == "done" for r in recs) and {r["bundle"] for r in recs} == set(BUNDLES)


def run_pairs(order, run_task, now, on_record=None, loop_deadline=LOOP_DEADLINE, total_limit=TOTAL_LIMIT,
              task_wall_cap=TASK_WALL_CAP, save_reserve=SAVE_RESERVE):
    """order 의 짝을 차례로 실행. run_task(bundle, entry, order_index, cap_s) -> 기록 dict(status 포함).
    now() 는 노트북 시작 후 경과 초. 규칙:
      - 짝 시작 시점 now() >= loop_deadline 이면 그 짝과 이후 전부 시작하지 않는다.
      - 한 과제의 상한 = min(task_wall_cap, total_limit - save_reserve - now()). 남은 시간이 30초 이하면 실행하지 않고 skipped_time_guard.
      - 맨 앞 짝은 스모크: smoke_verdict 가 사유를 내면 즉시 전체 ABORT(나머지 짝 실행 없음).
    반환 dict: pairs(짝별 기록), complete(완성된 짝 index 목록), skipped(시작 안 한 짝 index), aborted(사유 목록), incomplete(시작했으나 불완전)."""
    res = {"pairs": [], "complete": [], "skipped": [], "incomplete": [], "aborted": []}
    for k, entry in enumerate(order):
        if now() >= loop_deadline:
            res["skipped"] = [e["pair_index"] for e in order[k:]]
            break
        recs = []
        for slot, bundle in enumerate((entry["first"], entry["second"])):
            remaining = total_limit - save_reserve - now()
            if remaining <= 30:
                rec = {"instance_id": entry["instance_id"], "bundle": bundle, "pair_index": entry["pair_index"],
                       "order_index": 2 * entry["pair_index"] + slot, "status": "skipped_time_guard"}
            else:
                rec = run_task(bundle, entry, 2 * entry["pair_index"] + slot, min(task_wall_cap, remaining))
            recs.append(rec)
            if on_record:
                on_record(rec)
        res["pairs"].append(recs)
        if pair_complete(recs):
            res["complete"].append(entry["pair_index"])
        else:
            res["incomplete"].append(entry["pair_index"])
        if k == 0:
            reasons = smoke_verdict(recs)
            if reasons:
                res["aborted"] = reasons
                res["skipped"] = [e["pair_index"] for e in order[k + 1:]]
                break
    return res


# ---------------- 통계 ----------------
def sign_test_one_sided(wins, losses):
    """단측 부호검정: H1 = 'wins 쪽이 더 낫다'. p = P(X >= wins | n=wins+losses, 0.5). 갈린 과제가 0이면 1.0."""
    n = wins + losses
    if n == 0:
        return 1.0
    return sum(math.comb(n, k) for k in range(wins, n + 1)) / 2 ** n


def percentile(vals, q):
    """선형 보간 백분위(numpy 기본과 같음)."""
    v = sorted(vals)
    if not v:
        return None
    if len(v) == 1:
        return float(v[0])
    pos = (len(v) - 1) * q / 100.0
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def project_pairs(avail_s, per_task_s, n_pairs=47):
    """avail_s 안에 시작할 수 있는 짝 수(짝 시작 시각 < avail_s 이면 시작; 완주 여부는 따로) 와 그 중 avail_s 안에 끝나는 짝 수."""
    pair_s = 2 * per_task_s
    started = min(n_pairs, int(math.ceil(avail_s / pair_s)))
    finished = min(n_pairs, int(avail_s // pair_s))
    return started, finished
