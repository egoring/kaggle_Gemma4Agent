"""abv2 준비 테스트 (kanban t_a91556d8). CPU 전용. 실행: tests/run_tests.sh tests/abv2 -q"""
import hashlib
import json
import math
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "abv2"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "analysis"))
import abv2_lib as L  # noqa: E402
import abv2_summary as S  # noqa: E402
import make_abv2_kernel as MK  # noqa: E402

TASKS = (ROOT / "data/valset/valset_v2.txt").read_text().split()
PY = str(ROOT / ".venv/bin/python")


# ---------- 생성기 결정성 ----------
def test_generator_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    MK.main(a)
    MK.main(b)
    for f in ("abv2_v9v10.py", "kernel-metadata.json"):
        assert hashlib.sha256((a / f).read_bytes()).hexdigest() == hashlib.sha256((b / f).read_bytes()).hexdigest()
    # git 에 들어 있는 산출물과도 같아야 한다
    assert (a / "abv2_v9v10.py").read_bytes() == (ROOT / "kernels/abv2_v9v10/abv2_v9v10.py").read_bytes()
    assert (a / "kernel-metadata.json").read_bytes() == (ROOT / "kernels/abv2_v9v10/kernel-metadata.json").read_bytes()


def test_metadata_fields():
    m = json.loads((ROOT / "kernels/abv2_v9v10/kernel-metadata.json").read_text())
    assert m["id"] == "weense/gemma4-abv2-v9v10"
    assert m["is_private"] is True and m["enable_gpu"] is True and m["enable_internet"] is False
    assert m["machine_shape"] == "NvidiaL4"
    assert m["dataset_sources"] == ["metric/gemma-4-developer-agent-wheelhouse"]
    assert m["competition_sources"] == ["gemma-4-developer-agent"]
    assert m["model_sources"] == ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"]   # 1개
    assert m["kernel_sources"] == []


# ---------- 번들 sha 대조 ----------
@pytest.mark.parametrize("name", list(MK.EXPECTED))
def test_bundle_zip_sha_matches(name):
    zp = ROOT / "submissions" / f"{name}.zip"
    assert hashlib.sha256(zp.read_bytes()).hexdigest() == MK.EXPECTED[name]


@pytest.mark.parametrize("name", list(MK.EXPECTED))
def test_embedded_files_rebuild_same_sha(name):
    """생성기가 내장하는 파일로 노트북과 같은 방식으로 zip 을 다시 만들면 기대 sha 와 같다."""
    files = MK.bundle_files(name)
    out = []
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, t in sorted(files.items()):
            zi = zipfile.ZipInfo(n, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, t.encode("utf-8"))
    assert hashlib.sha256(buf.getvalue()).hexdigest() == MK.EXPECTED[name]


def test_generator_refuses_tampered_zip(monkeypatch):
    monkeypatch.setitem(MK.EXPECTED, "v10_temp10", "0" * 64)
    with pytest.raises(AssertionError):
        MK.bundle_files("v10_temp10")


def test_kernel_aborts_before_gpu_on_sha_mismatch(tmp_path):
    """기대 sha 를 일부러 틀리게 한 커널을 DRYRUN 으로 돌리면 B 단계에서 ABORT, 서버·루프 단계(C/E) 기록 없음."""
    src, _ = MK.build()
    bad = src.replace(MK.EXPECTED["v10_temp10"], "f" * 64, 1)
    assert bad != src
    k = tmp_path / "k.py"
    k.write_text(bad)
    work = tmp_path / "work"
    r = _run_dry(k, tmp_path, work)
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT B")
    assert "B_bundles" in meta["stages"] and not meta["stages"]["B_bundles"]["sha"]["v10_temp10"]["match"]
    assert not any(s in meta["stages"] for s in ("A_env", "C_plan", "E_loop"))
    assert "FINISH" in r.stdout


# ---------- 순서 ----------
def test_order_47_pairs_seed_fixed_and_balanced():
    o = L.make_order(TASKS, L.SEED)
    assert len(o) == 47 and len({e["instance_id"] for e in o}) == 47 and {e["instance_id"] for e in o} == set(TASKS)
    n_v9 = sum(1 for e in o if e["first"] == "v9_budgetfit")
    assert n_v9 in (23, 24)
    assert all({e["first"], e["second"]} == {"v9_budgetfit", "v10_temp10"} for e in o)
    assert o == L.make_order(TASKS, L.SEED)                       # 재현
    assert o == L.make_order(list(TASKS), L.SEED)
    assert o != L.make_order(TASKS, L.SEED + 1)                    # seed 가 실제로 영향
    assert [e["instance_id"] for e in o] != TASKS                  # 섞였다
    assert L.SEED == 20261009


# ---------- 스케줄러·시간 가드 ----------
class Clock:
    def __init__(self, t=0.0):
        self.t = t

    def __call__(self):
        return self.t


def fake_runner(clock, per_task_s, log, fail=None):
    def run(bundle, entry, idx, cap):
        log.append((entry["instance_id"], bundle, cap, clock.t))
        use = min(per_task_s, cap)
        clock.t += use
        status = "cut_by_time_guard" if per_task_s > cap else "done"
        rec = {"instance_id": entry["instance_id"], "bundle": bundle, "status": status, "pair_index": entry["pair_index"],
               "tool_calls": 5, "parse_error_hits": 0, "error": None, "resolved": False}
        if fail:
            rec.update(fail(bundle, entry))
        return rec
    return run


def test_scheduler_full_run_when_fast():
    ck, log = Clock(), []
    res = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log), ck)
    assert len(res["complete"]) == 47 and not res["incomplete"] and not res["skipped"] and not res["aborted"]
    assert len(log) == 94


def test_scheduler_no_new_pair_after_loop_deadline():
    ck, log = Clock(), []
    order = L.make_order(TASKS)
    per = 540.0                                           # 짝 1080초
    res = L.run_pairs(order, fake_runner(ck, per, log), ck)
    started = len(res["pairs"])
    assert started == math.ceil(L.LOOP_DEADLINE / (2 * per))     # 15900/1080 = 14.7 -> 15번째 짝까지 시작
    assert res["skipped"] == [e["pair_index"] for e in order[started:]]
    assert not res["incomplete"] and len(res["complete"]) == started   # 총 상한(5h40m) 안에서 마지막 짝도 완성
    # 시작한 모든 짝의 시작 시각 < LOOP_DEADLINE
    assert all(t < L.LOOP_DEADLINE for (_i, _b, _c, t) in log[0::2])


def test_scheduler_boundary_exactly_at_deadline_starts_nothing():
    ck, log = Clock(L.LOOP_DEADLINE), []
    res = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log), ck)
    assert not log and len(res["skipped"]) == 47
    ck2, log2 = Clock(L.LOOP_DEADLINE - 1), []
    res2 = L.run_pairs(L.make_order(TASKS), fake_runner(ck2, 100, log2), ck2)
    assert len(res2["pairs"]) >= 1 and log2 and log2[0][3] == L.LOOP_DEADLINE - 1   # 1초 전이면 시작한다


def test_scheduler_cap_never_exceeds_total_limit_and_incomplete_pair_excluded():
    # 마감 직전에 시작한 짝: 총 상한(5h40m)-저장 여유 때문에 cap 이 줄고, 두 번째 번들이 끊기면 짝은 불완전
    ck, log = Clock(L.LOOP_DEADLINE - 1), []
    res = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 20 * 60, log), ck, task_wall_cap=20 * 60)
    caps = [c for (_i, _b, c, _t) in log]
    assert all(c <= L.TOTAL_LIMIT - L.SAVE_RESERVE - t + 1e-6 for (_i, _b, c, t) in log)
    assert ck.t <= L.TOTAL_LIMIT - L.SAVE_RESERVE + 1e-6
    assert res["incomplete"] == [0] and res["complete"] == []     # 첫 번들은 20분 상한에서 정상, 둘째가 총 상한에 의해 끊김
    assert caps[0] <= 20 * 60


def test_task_wall_cap_is_15_minutes():
    assert L.TASK_WALL_CAP == 15 * 60 and L.LOOP_DEADLINE == 5 * 3600 + 15 * 60 and L.TOTAL_LIMIT == 5 * 3600 + 40 * 60
    ck, log = Clock(), []
    L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log), ck)
    assert max(c for (_i, _b, c, _t) in log) == 15 * 60


def test_smoke_abort_on_parse_error():
    ck, log = Clock(), []
    fail = lambda b, e: {"parse_error_hits": 2} if b == "v10_temp10" else {}
    res = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log, fail), ck)
    assert res["aborted"] and "v10_temp10: parse_error_hits=2" in res["aborted"][0]
    assert len(log) == 2 and len(res["skipped"]) == 46


def test_smoke_abort_on_zero_tool_calls_and_submit_patch_error():
    ck, log = Clock(), []
    res = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log, lambda b, e: {"tool_calls": 0}), ck)
    assert res["aborted"] and len(log) == 2
    ck, log = Clock(), []
    res = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log, lambda b, e: {"error": "submit_patch: path not found"}), ck)
    assert any("submit_patch" in r for r in res["aborted"]) and len(log) == 2


# ---------- 파싱 오류 감지 (round 1 🔴1) ----------
_TS = "  12:00:01 "
BENIGN_LOG = "\n".join([
    _TS + '🎯 Task Prompt: ValidationError is raised when JSONDecodeError happens in fastapi',
    _TS + '🔧 run_command {"command": "grep -rn \\"ValidationError\\" fastapi/"}',
    _TS + '  → fastapi/exceptions.py:12: class ValidationError(Exception): JSONDecodeError unable to parse',
    _TS + '  ✓ rich/markup.py: unable to parse markup tag ValidationError',
    _TS + '  ❌ ValidationError: 2 validation errors for X',
    _TS + '💭 (200 chars) "The previous tool call returned an error: tool call invalid, could not parse"',
    _TS + '💬 I will look at the ValidationError handling and the JSONDecodeError path now',
    _TS + '✅ Agent finished: fixed the unable to parse bug in rich',
    "Traceback (most recent call last):",
    "pydantic.ValidationError: x",
])
REAL_LOG_TEXT = "\n".join([
    _TS + '🔧 run_command {"command": "ls"}',
    _TS + '💬 Let me look. <|tool_call>call:run_command{command:<|"|>ls<|"|>}<tool_call|>',
])
REAL_LOG_FINAL = _TS + '✅ Agent finished: ```tool_code\nrun_command("ls")\n```'
REAL_LOG_NOTFOUND = _TS + "  ❌ Tool 'foo' not found.\nAvailable tools:\n"
REAL_LOG_NOTFOUND_PLAIN = "Tool 'foo' not found.\nAvailable tools: run_command"


def test_parse_errors_ignore_lookalike_words():
    assert L.count_parse_errors(BENIGN_LOG) == 0
    assert L.count_parse_errors("") == 0 and L.count_parse_errors(None) == 0


def test_parse_errors_count_real_cases():
    assert L.count_parse_errors(REAL_LOG_TEXT) >= 1
    assert L.count_parse_errors(REAL_LOG_FINAL) >= 1
    assert L.count_parse_errors(REAL_LOG_NOTFOUND) >= 1
    assert L.count_parse_errors(REAL_LOG_NOTFOUND_PLAIN) >= 1
    # '생각'/과제 프롬프트 줄에 같은 문구가 있어도 세지 않는다
    assert L.count_parse_errors(_TS + "💭 (30 chars) \"Tool 'foo' not found <|tool_call>\"") == 0
    assert L.count_parse_errors(_TS + "🎯 Task Prompt: Tool 'foo' not found") == 0


def test_smoke_verdict_with_log_derived_hits():
    def rec(bundle, log):
        return {"bundle": bundle, "parse_error_hits": L.count_parse_errors(log), "tool_calls": 5, "error": None, "status": "done"}
    assert L.smoke_verdict([rec("v9_budgetfit", BENIGN_LOG), rec("v10_temp10", BENIGN_LOG)]) == []
    for bad in (REAL_LOG_TEXT, REAL_LOG_NOTFOUND_PLAIN):
        r = L.smoke_verdict([rec("v9_budgetfit", BENIGN_LOG), rec("v10_temp10", bad)])
        assert r and "parse_error_hits=" in r[0]
    ck, log = Clock(), []
    lg = {"v9_budgetfit": BENIGN_LOG, "v10_temp10": BENIGN_LOG}
    ok = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log, lambda b, e: {"parse_error_hits": L.count_parse_errors(lg[b])}), ck)
    assert not ok["aborted"] and len(ok["complete"]) == 47
    ck, log = Clock(), []
    lg["v10_temp10"] = REAL_LOG_TEXT
    bad = L.run_pairs(L.make_order(TASKS), fake_runner(ck, 100, log, lambda b, e: {"parse_error_hits": L.count_parse_errors(lg[b])}), ck)
    assert bad["aborted"] and len(log) == 2


def test_smoke_only_first_pair_is_smoke():
    ck, log = Clock(), []
    order = L.make_order(TASKS)
    fail = lambda b, e: {"parse_error_hits": 3} if e["pair_index"] == 5 else {}
    res = L.run_pairs(order, fake_runner(ck, 100, log, fail), ck)
    assert not res["aborted"] and len(res["complete"]) == 47      # 2번째 이후의 파싱 오류는 중단 사유가 아니다


# ---------- 통계 ----------
def test_sign_test_hand_values():
    assert L.sign_test_one_sided(0, 0) == 1.0
    assert L.sign_test_one_sided(3, 0) == pytest.approx(1 / 8)
    assert L.sign_test_one_sided(5, 1) == pytest.approx((6 + 1) / 64)       # n=6, k>=5: C(6,5)+C(6,6)
    assert L.sign_test_one_sided(9, 6) == pytest.approx(sum(math.comb(15, k) for k in range(9, 16)) / 2 ** 15)
    assert L.sign_test_one_sided(2, 8) > 0.9


def test_percentile_matches_numpy_convention():
    assert L.percentile([10, 20, 30, 40], 50) == 25.0
    assert L.percentile([1, 2, 3, 4, 5], 90) == pytest.approx(4.6)
    assert L.percentile([7], 90) == 7.0


# ---------- abv2_summary: 가짜 데이터, 수동 계산과 일치 ----------
def _rec(iid, repo, bundle, resolved, wall, tools=10, err=None, patch=50, status="done", parse=0, oi=0):
    return L.make_record(instance_id=iid, repo=repo, bundle=bundle, order_index=oi, pair_index=0, status=status, resolved=resolved,
                         test_exit_code=0 if resolved else 1, agent_wall_s=wall, verify_s=5.0, tool_calls=tools, total_llm_calls=tools + 2,
                         agent_patch_chars=patch, error=err, parse_error_hits=parse)


def _fake_folder(tmp_path):
    """10과제: fastapi 4(f1~f4) rich 6(r1~r6). 손으로 정한 결과표 + 11번째(r7)는 v10 이 시간 가드로 잘려 짝 불완전."""
    F, R = "fastapi/fastapi", "Textualize/rich"
    # (iid, repo, v9 resolved, v10 resolved, v9 wall, v10 wall)
    spec = [("f1", F, 1, 1, 100, 110), ("f2", F, 1, 0, 200, 210), ("f3", F, 0, 0, 300, 310), ("f4", F, 0, 1, 400, 410),
            ("r1", R, 1, 0, 120, 130), ("r2", R, 0, 1, 220, 230), ("r3", R, 0, 1, 320, 330), ("r4", R, 0, 0, 420, 430),
            ("r5", R, 1, 1, 140, 150), ("r6", R, 0, 0, 240, 250)]
    recs = []
    for i, (iid, repo, a, b, wa, wb) in enumerate(spec):
        # 실패 분류용: f3 v9 -> 도구 예산(28회) 소진, r4 v9 -> 빈 패치, r6 v10 -> 파싱 오류, 나머지 실패 -> 테스트 실패
        ea = "Agent exceeded tool call budget (28 calls)" if iid == "f3" else None
        pa = 0 if iid == "r4" else 50
        recs.append(_rec(iid, repo, "v9_budgetfit", bool(a), wa, tools=28 if iid == "f3" else 10, err=ea, patch=0 if iid == "r4" else 50, oi=2 * i))
        recs.append(_rec(iid, repo, "v10_temp10", bool(b), wb, parse=2 if iid == "r6" else 0, oi=2 * i + 1))
    recs.append(_rec("r7", R, "v9_budgetfit", True, 50, oi=100))
    recs.append(_rec("r7", R, "v10_temp10", False, 600, status="cut_by_time_guard", oi=101))
    d = tmp_path / "abv2"
    d.mkdir()
    (d / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    return d


def test_summary_matches_hand_calculation(tmp_path):
    s = S.summarize(_fake_folder(tmp_path))
    assert s["complete_pairs"] == 10 and s["excluded_incomplete"] == ["r7"] and s["records"] == 22
    # 손 계산: v9 해결 = f1 f2 r1 r5 = 4 (fastapi 2, rich 2), v10 해결 = f1 f4 r2 r3 r5 = 5 (fastapi 2, rich 3)
    assert s["resolved"]["v9_budgetfit"]["total"] == 4 and s["resolved"]["v9_budgetfit"]["fastapi"] == 2 and s["resolved"]["v9_budgetfit"]["rich"] == 2
    assert s["resolved"]["v10_temp10"]["total"] == 5 and s["resolved"]["v10_temp10"]["fastapi"] == 2 and s["resolved"]["v10_temp10"]["rich"] == 3
    assert s["resolved"]["v9_budgetfit"]["n_fastapi"] == 4 and s["resolved"]["v9_budgetfit"]["n_rich"] == 6
    # 짝 표: 둘 다 = f1 r5 (2), v9만 = f2 r1 (2), v10만 = f4 r2 r3 (3), 둘 다 실패 = f3 r4 r6 (3)
    t = s["pair_table"]
    assert (t["both"], t["v9_only"], t["v10_only"], t["neither"], t["discordant"]) == (2, 2, 3, 3, 5)
    assert t["delta_v10_minus_v9"] == 1
    assert t["p_one_sided_v10_better"] == pytest.approx((math.comb(5, 3) + math.comb(5, 4) + math.comb(5, 5)) / 32) == pytest.approx(16 / 32)
    assert t["p_one_sided_v9_better"] == pytest.approx((math.comb(5, 2) + math.comb(5, 3) + math.comb(5, 4) + math.comb(5, 5)) / 32) == pytest.approx(26 / 32)
    # agent_wall: v9 = 100 200 300 400 120 220 320 420 140 240 -> 합 2460, 평균 246.0; 정렬 100 120 140 200 220 240 300 320 400 420 -> p50 230, p90 = 400 + 0.1*(420-400)=402? pos=8.1
    w = s["agent_wall"]["v9_budgetfit"]
    assert w["mean_s"] == pytest.approx(246.0) and w["p50_s"] == pytest.approx(230.0) and w["p90_s"] == pytest.approx(402.0)
    assert w["proj_mean_x120_h"] == pytest.approx(246.0 * 120 / 3600)
    assert w["mean_within_gate"] is True                                  # 8.2h <= 8.4h
    assert s["agent_wall"]["v10_temp10"]["mean_s"] == pytest.approx(256.0)
    # budget_hit: f3 v9 만 tool(28회 + 문구)
    assert s["budget_hit"]["v9_budgetfit"] == {"tool": 1, "time": 0, "turns": 0, "none": 9}
    assert s["budget_hit"]["v10_temp10"]["none"] == 10
    # 실패 분류: v9 실패 6개 = f3(시간·예산 초과) r4(빈 패치) f4 r2 r3 r6(테스트 실패 4); v10 실패 5개 = f2 r1 f3 r4(테스트 실패) + r6(도구 루프·형식 오류 -- 파싱 오류 2회)
    assert s["failure_classes"]["v9_budgetfit"] == {"빈 패치": 1, "패치 적용 실패": 0, "테스트 실패": 4, "시간·예산 초과": 1, "도구 루프·형식 오류": 0}
    assert s["failure_classes"]["v10_temp10"] == {"빈 패치": 0, "패치 적용 실패": 0, "테스트 실패": 4, "시간·예산 초과": 0, "도구 루프·형식 오류": 1}
    # 결정: v9 평균 246s > 210s -> (a) tool 28->40 아님. (b) 짝 과제 v10-v9 = +1 > -2 -> 제출 안 하는 조건 아님
    assert s["decision_a"]["next_candidate"].startswith("예산 유지") and s["decision_a"]["mean_le_3.5min"] is False
    assert s["decision_b"]["v10_minus_v9"] == 1 and s["decision_b"]["submit_v10"] is True


def test_decision_b_threshold():
    rc = lambda a, b: {"v9_budgetfit": {"total": a}, "v10_temp10": {"total": b}}
    assert S.decision_b(None, rc(10, 8))["submit_v10"] is False     # -2
    assert S.decision_b(None, rc(10, 9))["submit_v10"] is True      # -1


def test_decision_a_threshold():
    wall = {"v9_budgetfit": {"mean_s": 210.0}}
    assert S.decision_a(wall, {"rate": 0.25})["next_candidate"] == "tool 28->40"
    assert S.decision_a(wall, {"rate": 0.24})["next_candidate"].startswith("예산 유지")
    assert S.decision_a({"v9_budgetfit": {"mean_s": 211.0}}, {"rate": 0.5})["next_candidate"].startswith("예산 유지")


def test_classify_priority():
    base = dict(resolved=False, budget_hit="none", parse_error_hits=0, agent_patch_chars=10, error=None)
    assert L.classify_failure({**base, "resolved": True}) is None
    assert L.classify_failure(base) == "테스트 실패"
    assert L.classify_failure({**base, "agent_patch_chars": 0}) == "빈 패치"
    assert L.classify_failure({**base, "agent_patch_chars": 0, "budget_hit": "time"}) == "시간·예산 초과"
    assert L.classify_failure({**base, "parse_error_hits": 1}) == "도구 루프·형식 오류"
    assert L.classify_failure(base, "error: patch failed: x.py:1") == "패치 적용 실패"


# ---------- DRYRUN (S0부터 끝까지) ----------
def _run_dry(kernel_py, tmp, work):
    root = Path(tmp) / "input"
    wh = root / "datasets/metric/gemma-4-developer-agent-wheelhouse"
    sv = root / "models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2"
    cp = root / "competitions/gemma-4-developer-agent"
    for d in (wh, sv, cp):
        d.mkdir(parents=True, exist_ok=True)
    for i in range(31):
        (wh / f"pkg{i}-1.0-py3-none-any.whl").write_text("")
    (wh / "vllm-0.19.1-fake.whl").write_text("")
    (sv / "config.json").write_text("{}")
    (cp / "tasks.jsonl").write_text("")
    import os
    env = dict(os.environ, ABV2_DRYRUN="1", ABV2_INPUT_ROOT=str(root), ABV2_WORKDIR=str(work), ABV2_DATA_DIR=str(ROOT / "data/raw"))
    return subprocess.run([PY, str(kernel_py)], env=env, capture_output=True, text=True, timeout=300, cwd=str(ROOT))


@pytest.mark.skipif(not (ROOT / "data/raw/tasks.jsonl").exists(), reason="data/raw/tasks.jsonl 없음")
def test_dryrun_end_to_end(tmp_path):
    work = tmp_path / "work"
    r = _run_dry(ROOT / "kernels/abv2_v9v10/abv2_v9v10.py", tmp_path, work)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"] == "completed" and meta["dryrun"] is True
    for st in ("S0_diag", "S1_inputs", "B_bundles", "A_env", "C_plan", "C_dryrun_eval", "E_order", "E_loop", "E_done"):
        assert st in meta["stages"], st
    assert meta["stages"]["B_bundles"]["all_match"] is True
    assert meta["stages"]["S0_diag"]["ok"] is True and meta["S0_diag"]["input_tree"]
    assert meta["stages"]["C_plan"]["lora_flag_counts"] == {"--enable-lora": 0, "--max-loras": 0, "--max-lora-rank": 0, "--lora-modules": 0}
    # 번들 각자의 eval_config 값 그대로(240초, 28회, 8분, 80턴)
    for b in ("v9_budgetfit", "v10_temp10"):
        assert meta["stages"]["C_plan"]["eval_used"][b] == {"timeout_seconds": 240, "max_tool_calls": 28, "max_time_minutes": 8.0, "max_turns": 80}
    assert "temperature: 0.2" in meta["stages"]["C_plan"]["sampling"]["v9_budgetfit"]
    assert "temperature: 1.0" in meta["stages"]["C_plan"]["sampling"]["v10_temp10"]
    assert meta["pairs"]["complete"] == list(range(47)) and not meta["pairs"]["aborted"]
    # 산출물: 기록 항목 전부
    recs = [json.loads(x) for x in (work / "abv2/records.jsonl").read_text().splitlines()]
    assert len(recs) == 94
    need = {"instance_id", "repo", "bundle", "resolved", "test_exit_code", "agent_wall_s", "verify_s", "tool_calls", "total_llm_calls",
            "budget_hit", "agent_patch_chars", "error", "parse_error_hits", "order_index", "pair_index"}
    assert all(need <= set(x) for x in recs)
    assert {x["budget_hit"] for x in recs} <= {"tool", "time", "turns", "none"}
    assert sorted(x["order_index"] for x in recs) == list(range(94))
    for b in ("v9_budgetfit", "v10_temp10"):
        assert (work / "abv2" / b / "task_results.jsonl").exists() and (work / "abv2" / b / "test_outputs").is_dir()
        assert (work / "abv2" / b / "patches").is_dir()
    assert json.loads((work / "abv2/order.json").read_text()) == L.make_order(TASKS)
    # 요약 스크립트가 이 산출물을 그대로 읽는다
    s = S.summarize(work / "abv2")
    assert s["complete_pairs"] == 47
    assert s["resolved"]["v9_budgetfit"]["total"] == sum(1 for x in recs if x["bundle"] == "v9_budgetfit" and x["resolved"])
    # run_meta 에 패키지 버전, S0 진단, KV 토큰 자리(DRYRUN 은 서버 없음)
    assert {"swegemma", "adk-submission", "google-adk", "vllm"} <= set(meta["versions"])
