"""min_tokens 탐침·예비 검사·arm 별 워밍업 시험 (t_3042a301 round 2). 실행: python3 -m pytest tests/lorabench -q
DRYRUN 시험은 kernels/lorabench/lorabench.py (gitignore) 가 있을 때만 돈다 (.venv_h0211 필요)."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
sys.path.insert(0, os.path.join(ROOT, "src", "lorabench"))
import lorabench_lib as LB  # noqa: E402
import lorabench_summary as LS  # noqa: E402

KERNEL = os.path.join(ROOT, "kernels", "lorabench", "lorabench.py")
PY = os.path.join(ROOT, ".venv_h0211", "bin", "python")
needs_kernel = pytest.mark.skipif(not (os.path.exists(KERNEL) and os.path.exists(PY)), reason="커널/venv 없음")


# ---- 순수 판정 함수 ----
def test_judge_probe_pass_fail_indeterminate():
    n = LB.PROBE_TOKENS
    assert LB.judge_min_tokens_probe(n, n, 1) == "PASS"
    assert LB.judge_min_tokens_probe(n, 1, 1) == "FAIL"            # min_tokens 무시: probe 가 일찍 끝남
    assert LB.judge_min_tokens_probe(n, None, None, probe_ok=False) == "FAIL"
    assert LB.judge_min_tokens_probe(n, n, n) == "INDETERMINATE"   # 답이 원래 길어 구분 불가
    assert LB.judge_min_tokens_probe(n, n, None, control_ok=False) == "INDETERMINATE"


def test_probe_bodies_differ_only_in_min_tokens_and_ignore_eos():
    p, c = LB.probe_bodies("m")
    assert p["min_tokens"] == p["max_tokens"] == 64 and p["ignore_eos"] is True and p["chat_template_kwargs"] == {"enable_thinking": False}
    assert "min_tokens" not in c and "ignore_eos" not in c and c["max_tokens"] == 64
    assert {k: v for k, v in p.items() if k not in ("min_tokens", "ignore_eos")} == c


def test_prelim_violation():
    ok = dict(ok=True, completion_match=True)
    assert not LB.prelim_violation(ok)
    assert LB.prelim_violation(dict(ok=True, completion_match=False))
    assert not LB.prelim_violation(dict(ok=False, completion_match=False))      # 요청 실패는 불일치가 아니다


def test_pick_warm_request_longest_prompt_and_cap():
    traces = [dict(trace="a", requests=[dict(step=1, trace_prompt_tokens=100, completion_tokens=10), dict(step=2, trace_prompt_tokens=900, completion_tokens=5000)]),
              dict(trace="b", requests=[dict(step=1, trace_prompt_tokens=900, completion_tokens=1), dict(step=2, trace_prompt_tokens=300, completion_tokens=1)])]
    tid, rq = LB.pick_warm_request(traces)
    assert (tid, rq["step"]) == ("a", 2)                  # 동률이면 앞선 것
    assert LB.warm_tokens(rq["completion_tokens"]) == 256 and LB.warm_tokens(7) == 7


# ---- DRYRUN (가짜 서버) ----
def run_dry(tmp_path, extra_env, limit="10200"):
    env = dict(os.environ, **extra_env)
    subprocess.run(["bash", os.path.join(ROOT, "tests", "lorabench", "run_dryrun.sh"), str(tmp_path), limit], env=env, cwd=ROOT, capture_output=True, text=True, timeout=600)
    work = tmp_path / "work"
    meta = json.loads((work / "run_meta.json").read_text(encoding="utf-8"))
    req = work / "lorabench_requests.jsonl"
    recs = [json.loads(ln) for ln in req.read_text(encoding="utf-8").splitlines() if ln.strip()] if req.exists() else []
    return meta, recs, work


@needs_kernel
def test_dryrun_server_ignores_min_tokens_aborts_before_any_measured_a0(tmp_path):
    meta, recs, _ = run_dry(tmp_path, {"LORABENCH_ENFORCE_ABORT": "1", "LORABENCH_FAKE_IGNORE_MIN": "1"})
    assert meta["min_tokens_probe"]["verdict"] == "FAIL" and meta["final"].startswith("ABORT: min_tokens/ignore_eos 미적용")
    assert [r for r in recs if r["arm"] == "A0" and not r.get("warmup")] == []        # 측정 A0 0개
    assert recs == []                                                                  # 워밍업도 보내기 전에 중단


@needs_kernel
def test_dryrun_default_passes_and_runs_all_stages(tmp_path):
    meta, recs, work = run_dry(tmp_path, {"LORABENCH_ENFORCE_ABORT": "1"})
    assert meta["min_tokens_probe"]["verdict"] == "PASS" and meta["final"] == "completed"
    assert {r["arm"] for r in recs if not r.get("warmup")} >= {"A0", "A1", "A2", "S1base"}
    # G3: arm(·round)마다 warm 기록이 정확히 1개, 태그 `<arm>-w<round>`, 판정 제외
    warm = [r for r in recs if r.get("warmup")]
    keys = sorted((r["arm"], r["round"]) for r in warm)
    assert keys == sorted(set(keys)) and set(keys) == {("A0", "m"), ("A0", "r"), ("A1", "m"), ("A2", "m"), ("S1base", "m"), ("A1", "r")}, keys
    assert all(r["tag"] == f"{r['arm']}-w{r['round']}" and r["trace_prompt_tokens"] > 0 for r in warm)
    # 가장 긴 prompt 요청 + completion = min(기록, 256)
    assert all(r["expect_completion"] <= 256 for r in warm)
    # 워밍업 기록을 지우고 다시 요약해도 summary 가 같다
    recs_path, attach = work / "lorabench_requests.jsonl", work / "lorabench_attach.json"
    full, nowarm = tmp_path / "s_full.json", tmp_path / "s_nowarm.json"
    subprocess.run([sys.executable, os.path.join(ROOT, "analysis", "lorabench_summary.py"), str(recs_path), str(attach), "--out", str(full)], check=True, capture_output=True)
    stripped = tmp_path / "nowarm.jsonl"
    stripped.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs if not r.get("warmup")), encoding="utf-8")
    subprocess.run([sys.executable, os.path.join(ROOT, "analysis", "lorabench_summary.py"), str(stripped), str(attach), "--out", str(nowarm)], check=True, capture_output=True)
    assert full.read_bytes() == nowarm.read_bytes()
    # 커널이 쓴 summary 의 n_records 도 워밍업을 세지 않는다
    ksum = json.loads((work / "lorabench_summary.json").read_text(encoding="utf-8"))
    assert ksum["meta"]["n_records"] == sum(1 for r in recs if not r.get("warmup"))


@needs_kernel
def test_dryrun_indeterminate_probe_then_first_a0_mismatch_aborts_within_3(tmp_path):
    meta, recs, _ = run_dry(tmp_path, {"LORABENCH_ENFORCE_ABORT": "1", "LORABENCH_FAKE_PROBE_INDET": "1", "LORABENCH_FAKE_MISMATCH_A0": "1"})
    assert meta["min_tokens_probe"]["verdict"] == "INDETERMINATE" and meta["final"].startswith("ABORT: A0 본 측정 첫")
    measured = [r for r in recs if r["arm"] == "A0" and not r.get("warmup")]
    assert 1 <= len(measured) <= LB.PRELIM_N and meta["prelim_abort"]["n_measured_a0"] == len(measured)


@needs_kernel
def test_dryrun_without_enforce_records_only(tmp_path):
    """ollama·dryrun 기본 동작: FAIL 이어도 중단하지 않고 기록만 한다 (G1 로컬 ollama 경로와 같은 분기)."""
    meta, recs, _ = run_dry(tmp_path, {"LORABENCH_FAKE_IGNORE_MIN": "1"})
    assert meta["min_tokens_probe"]["verdict"] == "FAIL" and meta["min_tokens_probe"]["enforced"] is False
    assert any(r["arm"] == "A0" and not r.get("warmup") for r in recs)
