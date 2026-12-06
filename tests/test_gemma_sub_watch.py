#!/usr/bin/env python3
"""Tests (a)-(e) for reviewer-bot gemma_sub_watch.py ERROR->rescore alert. Fake kaggle CSV, tmp state file.
Run: python3 tests/test_gemma_sub_watch.py"""
import json, os, pathlib, runpy, subprocess, sys, tempfile, types

SCRIPT = os.path.expanduser("~/.hermes/profiles/reviewer-bot/scripts/gemma_sub_watch.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import quiet_hours

TMP = pathlib.Path(tempfile.mkdtemp())
HDR = "ref,fileName,date,description,status,publicScore,privateScore\r\n"


def run(state, rows, now):
    """one watcher tick; rows = {ref: (status, score)}; returns list of emitted messages."""
    sp = TMP / "state.json"
    sp.write_text(json.dumps(state))
    os.environ.update(GEMMA_WATCH_STATE=str(sp), GEMMA_SCORING_JSONL=str(TMP / "s.jsonl"), GEMMA_NOW=now)
    csv = HDR + "".join(f"{r},submission.zip,2026-10-08 00:00:00,d,SubmissionStatus.{s},{sc},\r\n" for r, (s, sc) in rows.items())
    got = []
    real_run, real_emit = subprocess.run, quiet_hours.emit
    subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=0, stdout=csv, stderr="")
    quiet_hours.emit = lambda msgs, name: got.extend(msgs)
    try:
        try:
            runpy.run_path(SCRIPT, run_name="__main__")
        except SystemExit:
            pass
    finally:
        subprocess.run, quiet_hours.emit = real_run, real_emit
    return got, json.loads(sp.read_text())


W = {"ref": "1", "submitted_utc": "2026-10-08T00:00:00Z", "note": "n1"}


def fresh():
    return {"watch": [W], "seen": {"1": {"last_pending_seen_utc": "2026-10-08T10:00:00Z"}}}


ok = []


def check(name, cond, extra=""):
    ok.append(cond)
    print(("PASS " if cond else "FAIL ") + name, extra)


# (a) PENDING -> ERROR: exactly one first-result alert, status=ERROR kept in seen
m, s = run(fresh(), {"1": ("ERROR", "")}, "2026-10-08T20:00:00Z")
check("a PENDING->ERROR 1 alert", len(m) == 1 and "[Gemma 제출 결과]" in m[0] and s["seen"]["1"]["status"] == "ERROR", m)
# (b) ERROR -> COMPLETE 0.06 within 72h: one rescore alert
m, s = run(s, {"1": ("COMPLETE", "0.06")}, "2026-10-09T07:00:00Z")
check("b ERROR->COMPLETE rescore 1 alert", len(m) == 1 and m[0].startswith("[Gemma 재채점] 1 · n1 · ERROR → 0.06"), m)
# (c) repeated ticks afterwards: 0 alerts (and still ERROR-stays-ERROR gives 0 as well)
m2, s = run(s, {"1": ("COMPLETE", "0.06")}, "2026-10-09T07:10:00Z")
m3, s = run(s, {"1": ("COMPLETE", "0.06")}, "2026-10-09T07:20:00Z")
check("c repeat after rescore 0 alerts", m2 == [] and m3 == [], (m2, m3))
m4, _ = run(run(fresh(), {"1": ("ERROR", "")}, "2026-10-08T20:00:00Z")[1], {"1": ("ERROR", "")}, "2026-10-08T20:10:00Z")
check("c2 ERROR stays ERROR 0 alerts", m4 == [], m4)
# (d) ERROR then COMPLETE at 73h: 0 alerts, and kaggle is not even needed
_, s = run(fresh(), {"1": ("ERROR", "")}, "2026-10-08T20:00:00Z")  # done_seen 20:00 on 10-08
m, s2 = run(s, {"1": ("COMPLETE", "0.06")}, "2026-10-11T21:00:00Z")  # +73h
check("d COMPLETE at 73h 0 alerts", m == [] and s2["seen"]["1"]["status"] == "ERROR", m)
m, _ = run(s, {"1": ("COMPLETE", "0.06")}, "2026-10-11T19:00:00Z")  # +71h control
check("d2 COMPLETE at 71h 1 alert (control)", len(m) == 1, m)
# (e) legacy COMPLETE path: PENDING->COMPLETE one alert, then none; done COMPLETE never re-checked
m, s = run(fresh(), {"1": ("COMPLETE", "0.12")}, "2026-10-08T20:00:00Z")
check("e PENDING->COMPLETE 1 alert", len(m) == 1 and "[Gemma 제출 결과]" in m[0] and "public 0.12" in m[0], m)
m, _ = run(s, {"1": ("COMPLETE", "0.12")}, "2026-10-08T20:10:00Z")
check("e2 no repeat", m == [])
print(f"{sum(ok)}/{len(ok)} passed")
sys.exit(0 if all(ok) else 1)
