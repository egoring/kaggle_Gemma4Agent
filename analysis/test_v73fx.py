"""analysis/test_v73fx.py : v73fx 판정 스크립트(analysis/v73fx_verdict.py) 가짜 trace 시험. 실행: python3 -B analysis/test_v73fx.py
다섯 묶음: (1) 측정 함수(Done 종료 / 요약 종료 / 생각만 있는 글 / BudgetExceeded 뒤 호출 / submit 없이 종료 / 잘린 실행 / 다른 종류 BudgetExceeded)
(2) 판정 문구(FX PASS / FAIL / HARM 경계 / INVALID / 표본 부족 경계 / 한 경로만 미검증) (3) 로컬 가짜 LLM 실행 trace(있으면)로 측정 (4) 실제 v68late trace(있으면)로 측정이 죽지 않는지.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
import v73fx_verdict as V  # noqa: E402

T0 = 1_000_000.0


def ex(ts, ev="thinking"):
    return {"event_type": ev, "timestamp": T0 + ts}


def call_step(i, name, ts, obs_ts, content):
    return {"step_id": i, "source": "agent", "message": "t", "extra": ex(ts),
            "tool_calls": [{"tool_call_id": f"c{i}", "function_name": name, "arguments": {}, "extra": {"timestamp": T0 + ts}}],
            "observation": {"content": json.dumps(content), "extra": {"timestamp": T0 + obs_ts}}}


def text_steps(i, ts, msg):
    """실제 trace 와 같다: 같은 시각의 thinking step 과 final step 두 개."""
    return [{"step_id": i, "source": "agent", "message": "reasoning", "extra": ex(ts)}, {"step_id": i + 1, "source": "agent", "message": msg, "extra": ex(ts, "final")}]


OK = {"status": "ok", "stdout": "", "exit_code": 0}
BUD = {"status": "error", "error_type": "BudgetExceeded", "error_message": "Tool call budget exhausted (40 calls)"}
TURN = {"status": "error", "error_type": "BudgetExceeded", "error_message": "Turn budget exhausted (80 turns)"}
SUB = {"status": "ok", "patch_size": 100, "files_changed": 1}
SUMMARY = "I fixed the issue by changing the function " + "word " * 40


def trace(*groups):
    steps = [{"step_id": 1, "source": "system", "message": "x"}]
    for g in groups:
        steps += g if isinstance(g, list) else [g]
    for n, s in enumerate(steps, 1):
        s["step_id"] = n
    return {"steps": steps}


def normal(n=3, t=10.0):
    return [call_step(0, "run_command", t + k, t + k + 0.1, OK) for k in range(n)]


def A(tail=1.0, msg="Done"):   # submit 응답 100.0 -> 글 100+tail
    return trace(normal(), call_step(0, "submit_patch", 99.0, 100.0, SUB), text_steps(0, 100.0 + tail, msg))


def D(tail_b=3.0, extra_calls=0):   # BudgetExceeded 응답 200.0, (여분 호출 extra_calls), submit, 글
    t = 200.0
    steps = [normal(), call_step(0, "run_command", 199.0, t, BUD)]
    for k in range(extra_calls):
        steps.append(call_step(0, "run_command", t + k + 0.5, t + k + 1.0, BUD))
    sub_t = t + extra_calls + 1.0
    steps += [call_step(0, "submit_patch", sub_t - 0.5, sub_t, SUB), text_steps(0, t + tail_b, "Done")]
    return trace(*steps)


def check(name, got, want):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + name, got, "" if ok else f"(기대 {want})")
    return ok


def near(name, got, want):
    ok = got is not None and abs(got - want) < 1e-6
    print(("PASS " if ok else "FAIL ") + name, got, "" if ok else f"(기대 {want})")
    return ok


def run_types(spec, iids):
    return [(t, iids[i % len(iids)]) for i, t in enumerate(spec)]


def build(tmp, bundle, spec, iids, control_ok=True, herr_at=None):
    """spec: 실행 종류 목록(첫 번째가 대조). 종류: done sum budfast budslow nosub(submit 없이 종료, 오류) empty(빈 패치) cut(submit 없이 끝났지만 패치는 있음, 오류 없음). 반환 raw 폴더, grades 경로."""
    raw = tmp / bundle
    recs, grades = [], []
    for i, t in enumerate(spec):
        iid = "rich_3718" if i == 0 else iids[(i - 1) % len(iids)]
        tr = {"done": lambda: A(), "sum": lambda: A(8.0, SUMMARY), "budfast": lambda: D(3.0), "budslow": lambda: D(30.0, 6), "empty": lambda: A(),
              "nosub": lambda: trace(normal(), text_steps(0, 50.0, "I am finished and did nothing special.")), "cut": lambda: trace(normal(), text_steps(0, 50.0, "stopped"))}[t]()
        d = raw / bundle / "runs" / f"{i:02d}_{iid}" / "traces"
        d.mkdir(parents=True)
        (d / f"trace_{iid}.json").write_text(json.dumps(tr))
        nosub, empty = t == "nosub", t in ("nosub", "empty")
        recs.append({"instance_id": iid, "bundle": bundle, "status": "done", "run_index": i, "agent_wall_s": 120.0, "budget_hit": "tool" if t.startswith("bud") else "none",
                     "agent_patch_chars": 0 if empty else 500, "error": ("Agent completed execution without calling submit_patch." if nosub else ("boom" if herr_at == i else None))})
        grades.append({"instance_id": iid, "run_index": i, "resolved": (iid == "rich_3718" and control_ok) or (i % 3 == 0 and iid != "rich_3718"), "harness_error": False})
    (raw / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs))
    gp = tmp / f"{bundle}_grades.jsonl"
    gp.write_text("\n".join(json.dumps(g) for g in grades))
    return str(raw), str(gp)


IIDS = ["fastapi_14616", "fastapi_15280", "rich_3105", "rich_3935", "rich_3944"]


def verdict(tmp, new_spec, base_spec, tag, **kw):
    n = build(tmp, f"new_{tag}", new_spec, IIDS, **kw)
    b = build(tmp, f"base_{tag}", base_spec, IIDS)
    return V.run(n[0], n[1], b[0], b[1])


def main():
    oks = []
    # (1) 측정
    m = V.measure(A(1.0))
    oks += [near("A Done: tail_submit", m["tail_submit"], 1.0), check("A Done: final_words", m["final_words"], 1), check("A 끝: submit", m["ended_submit"], True), check("A 예산 응답 없음", m["got_budget"], False)]
    m = V.measure(A(8.0, SUMMARY))
    oks += [near("B 요약: tail_submit", m["tail_submit"], 8.0), check("B 요약: final_words(생각 제외 아님, 본문 단어 수)", m["final_words"], len(SUMMARY.split()))]
    m = V.measure(A(2.0, "<|channel>thought\nlong reasoning here<channel|>Done"))
    oks += [check("생각 블록을 뺀 단어 수", m["final_words"], 1)]
    m = V.measure(A(2.0, "<|channel>thought\nonly thinking, never closed"))
    oks += [check("닫히지 않은 생각만 있는 글 -> 0단어", m["final_words"], 0)]
    tr = A(2.0)
    tr["steps"] = [s for s in tr["steps"] if (s.get("extra") or {}).get("event_type") != "final"]
    oks += [check("final step 없음 -> 0단어", V.measure(tr)["final_words"], 0)]
    m = V.measure(D(3.0))
    oks += [near("D 예산 뒤 submit: tail_budget", m["tail_budget"], 3.0), check("D calls_after_budget", m["calls_after_budget"], 0), near("D tail_submit", m["tail_submit"], 2.0),
            check("D 예산 받음", m["got_budget"], True)]
    m = V.measure(D(30.0, 6))
    oks += [check("E 예산 뒤 여분 호출 6", m["calls_after_budget"], 6), near("E tail_budget", m["tail_budget"], 30.0)]
    m = V.measure(trace(normal(), text_steps(0, 50.0, "finished")))
    oks += [check("F submit 없이 종료: ended_submit", m["ended_submit"], False), check("F tail_submit None", m["tail_submit"], None), check("F 예산 없음", m["got_budget"], False)]
    m = V.measure(trace(normal(), call_step(0, "submit_patch", 99.0, 100.0, SUB)))
    oks += [check("G submit 이 마지막 step(글 없음): 센 실행 아님", m["ended_submit"], False)]
    m = V.measure(trace(normal(), call_step(0, "run_command", 9.0, 10.0, TURN), call_step(0, "submit_patch", 99.0, 100.0, SUB), text_steps(0, 101.0, "Done")))
    oks += [check("H 다른 종류 BudgetExceeded(턴)는 예산 응답이 아님", m["got_budget"], False)]
    nud = trace(normal(), {"step_id": 0, "source": "system", "message": "Please continue", "extra": ex(20.0, "continuation_nudge")}, text_steps(0, 30.0, "x"))
    oks += [check("nudge 수", V.measure(nud)["n_nudges"], 1)]
    # (2) 판정
    tmp = Path(tempfile.mkdtemp(prefix="v73fx_t_", dir=os.environ.get("TMPDIR")))
    base_ok = ["done"] + ["sum"] * 14 + ["budslow"] * 6 + ["sum"] * 5   # 26실행, 느린 기준선 (빈 패치 0)
    new_pass = ["done"] + ["done"] * 10 + ["budfast"] * 4 + ["nosub"]       # 16실행
    new, base, dec = verdict(tmp, new_pass, base_ok, "pass")
    print("\n".join(V.report(new, base, dec).split("\n")[:6]))
    oks += [check("FX PASS", dec["final"], "FX PASS"), check("PASS: SUBMIT", dec["paths"]["SUBMIT"][0], "PASS"), check("PASS: BUDGET", dec["paths"]["BUDGET"][0], "PASS"),
            check("PASS: 실행 수 16/26", (new["n_runs"], base["n_runs"]), (16, 26)), check("PASS: n_submit(done 11 + budfast 4)", new["n_submit"], 15), check("PASS: n_budget", new["n_budget"], 4),
            check("기준선 SUBMIT 은 FAIL 이어야 시험이 의미 있다(요약 8초)", V.path_status(base)["SUBMIT"][0], "FAIL"), check("PASS: HARM 아님(nosub 1건)", dec["harm"], False),
            check("PASS: 'without calling submit_patch' 1건", new["n_no_submit_end"], 1)]
    new, base, dec = verdict(tmp, ["done"] + ["sum"] * 15, base_ok, "failsum")
    oks += [check("요약으로 끝남 -> SUBMIT FAIL -> FAIL", (dec["paths"]["SUBMIT"][0], dec["final"]), ("FAIL", "FAIL"))]
    new, base, dec = verdict(tmp, ["done"] + ["done"] * 11 + ["budslow"] * 4, base_ok, "failbud")
    oks += [check("예산 뒤 계속 호출 -> BUDGET FAIL -> FAIL", (dec["paths"]["BUDGET"][0], dec["final"]), ("FAIL", "FAIL"))]
    # HARM 경계: 기준선 빈 패치 0 -> new 2건(16실행)이면 delta 2.0 이라 HARM 아님, 3건이면 HARM
    new, base, dec = verdict(tmp, ["done"] * 14 + ["empty"] * 2, base_ok, "h2")
    oks += [check("HARM 경계: +2건은 HARM 아님", (dec["harm"], round(dec["harm_delta_per16"], 6)), (False, 2.0)), check("  -> FX PASS", dec["final"], "FX PASS")]
    new, base, dec = verdict(tmp, ["done"] * 13 + ["empty"] * 3, base_ok, "h3")
    oks += [check("HARM 경계: +3건은 HARM", (dec["harm"], dec["final"]), (True, "HARM"))]
    # 기준선에도 빈 패치 2건(26실행) -> 비율 환산: base 2/26*16=1.23, new 3/16*16=3 -> delta 1.77 -> HARM 아님
    base_bad = ["done"] + ["sum"] * 12 + ["empty"] * 2 + ["budslow"] * 6 + ["sum"] * 5
    new, base, dec = verdict(tmp, ["done"] * 13 + ["empty"] * 3, base_bad, "hrate")
    oks += [check("HARM: 비율로 환산(기준선 2/26)", (dec["harm"], round(dec["harm_delta_per16"], 3)), (False, 1.769))]
    # INVALID
    new, base, dec = verdict(tmp, new_pass, base_ok, "ctrl", control_ok=False)
    oks += [check("대조 미해결 -> INVALID", dec["final"], "INVALID")]
    new, base, dec = verdict(tmp, new_pass, base_ok, "herr", herr_at=3)
    oks += [check("하네스 오류 -> INVALID", (dec["final"], len(new["harness_errors"])), ("INVALID", 1))]
    # 표본 부족
    new, base, dec = verdict(tmp, ["done"] * 3 + ["cut"] * 13, base_ok, "few")
    oks += [check("submit 3건·예산 0건 -> 둘 다 미검증 -> 미검증", (dec["paths"]["SUBMIT"][0], dec["paths"]["BUDGET"][0], dec["final"]), ("미검증", "미검증", "미검증"))]
    new, base, dec = verdict(tmp, ["done"] * 4 + ["cut"] * 12, base_ok, "bound4")
    oks += [check("submit 4건(대조 포함) 경계는 검증됨 -> SUBMIT PASS, BUDGET 미검증 -> FX PASS", (new["n_submit"], dec["paths"]["SUBMIT"][0], dec["paths"]["BUDGET"][0], dec["final"]), (4, "PASS", "미검증", "FX PASS"))]
    new, base, dec = verdict(tmp, ["done"] * 4 + ["budfast"] * 2 + ["cut"] * 10, base_ok, "few2")
    oks += [check("예산 2건 -> BUDGET 미검증(PASS 아님)", (new["n_budget"], dec["paths"]["BUDGET"][0]), (2, "미검증"))]
    new, base, dec = verdict(tmp, ["done"] * 4 + ["budfast"] * 3 + ["cut"] * 9, base_ok, "bound3")
    oks += [check("예산 3건 경계는 검증됨", (new["n_budget"], dec["paths"]["BUDGET"][0]), (3, "PASS"))]
    shutil.rmtree(tmp, ignore_errors=True)
    # (3) 로컬 가짜 LLM trace
    loc = ROOT / "analysis" / "v73fx_local" / "runs"
    for lab, want in (("submit", (True, 1, False)), ("summary", (True, None, False)), ("budget", (True, 1, True))):
        p = next(iter((loc / lab / "work" / "compare").glob("*/traces/trace_*.json")), None) if (loc / lab).exists() else None
        if p is None:
            print("SKIP 로컬 trace 없음:", lab)
            continue
        m = V.measure(str(p))
        oks.append(check(f"로컬 가짜 LLM {lab}: submit 로 끝남/단어/예산", (m["ended_submit"], m["final_words"] if want[1] is not None else None, m["got_budget"]), want))
        if lab == "summary":
            oks.append(check("로컬 summary: 단어 > 3", m["final_words"] > 3, True))
        if lab == "budget":
            oks.append(check("로컬 budget: 가짜 서버는 프롬프트를 따르지 않고 41~45번째를 거부당함 -> 첫 거부 뒤 호출 4건(측정 확인용)", m["calls_after_budget"], 4))
    # (4) 실제 v68late trace 로 죽지 않는지
    real = ROOT / "results" / "compare_v68late" / "raw" / "compare" / "v68_nog_tools34" / "runs"
    if real.exists():
        res = [V.measure(str(p)) for p in sorted(real.glob("*/traces/trace_*.json"))]
        oks.append(check("실제 trace 측정이 죽지 않음(건수>0, 시각 있음)", (len(res) > 0, all(r["ok_ts"] for r in res)), (True, True)))
        sub = [r["tail_submit"] for r in res if r["ended_submit"]]
        print("  참고: 실제 v68late(요약 종료) tail_submit 중앙값", None if not sub else round(sorted(sub)[len(sub) // 2], 2), "n_submit", len(sub), "/", len(res))
    print("ALL PASS" if all(oks) else "SOME FAIL", sum(oks), "/", len(oks))
    return 0 if all(oks) else 1


if __name__ == "__main__":
    sys.exit(main())
