"""S0 진단·경로 탐색·pip 가드 테스트 (t_af434184). 가짜 /kaggle/input 루트를 tmp 에 만들어 root 인자로 주입한다. CPU 전용.
실행: tests/run_tests.sh tests/lora_p1 -q"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "lora_p1"))
import inputs as I  # noqa: E402

def _ci_fs():
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "aB").write_text("")
        return (Path(t) / "ab").exists()


CASE_INSENSITIVE_FS = _ci_fs()
TRAIN = "gemma-4-31b-it-qat-q4_0-unquantized"
SERVE = "gemma-4-31b-it-qat-w4a16-ct"


def touch(p, text=""):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def make_root(tmp, layout, n_whl=31, with_p1=True, with_models=True, with_comp=True, whl_dir_name=None, train_case="transformers", skip=()):
    """layout: 'nested'(datasets/<owner>/<slug>, 지금 형식) | 'flat'(/kaggle/input/<slug>)"""
    r = Path(tmp) / "input"
    r.mkdir(parents=True)
    if layout == "nested":
        wh, p1 = r / "datasets/metric/gemma-4-developer-agent-wheelhouse", r / "datasets/weense/gemma4-lora-p1-data"
        sv = r / f"models/google/gemma-4/other/{SERVE}/2"
        tr = r / f"models/google/gemma-4/{train_case}/{TRAIN}/2"
        cp = r / "competitions/gemma-4-developer-agent"
    else:
        wh, p1 = r / "gemma-4-developer-agent-wheelhouse", r / "gemma4-lora-p1-data"
        sv = r / f"gemma-4-31b-it-qat-w4a16-ct-other/{SERVE}/2"   # 모델은 평탄 형식에서 슬러그 폴더 아래에 있다고 가정
        tr = r / f"gemma-4-transformers/{train_case}/{TRAIN}/2"
        cp = r / "gemma-4-developer-agent"
    if "wheelhouse" not in skip:
        for i in range(n_whl):
            touch(wh / f"pkg{i}-1.0-py3-none-any.whl")
        touch(wh / "vllm-0.19.1-cp312-fake.whl")
    if with_p1 and "p1_data" not in skip:
        touch(p1 / "train.jsonl")
        touch(p1 / I.PEFT_WHL)
    if with_models:
        if "serve_model" not in skip:
            touch(sv / "config.json", "{}")
        if "train_model" not in skip:
            touch(tr / "config.json", "{}")
    if with_comp and "data_dir" not in skip:
        touch(cp / "tasks.jsonl")
    return r, dict(wh=wh, p1=p1, sv=sv, tr=tr, cp=cp)


def _check(resolved, paths):
    assert len(resolved) == 5 and set(resolved) == set(I.KINDS)
    assert Path(resolved["wheelhouse"]["path"]) == paths["wh"]
    assert Path(resolved["p1_data"]["path"]) == paths["p1"]
    assert Path(resolved["train_model"]["path"]) == paths["tr"]
    assert Path(resolved["serve_model"]["path"]) == paths["sv"]
    assert Path(resolved["data_dir"]["path"]) == paths["cp"]
    assert all(v["method"] in ("primary", "alt", "glob") for v in resolved.values())


def test_a_nested_datasets_owner_slug_all_5_primary(tmp_path):
    r, p = make_root(tmp_path, "nested")
    res, problems = I.resolve_all(r)
    assert problems == []
    _check(res, p)
    assert {v["method"] for v in res.values()} == {"primary"}
    assert res["wheelhouse"]["n_whl"] == 32


def test_b_flat_slug_all_5_found(tmp_path):
    r, p = make_root(tmp_path, "flat")
    res, problems = I.resolve_all(r)
    assert problems == []
    _check(res, p)
    assert res["wheelhouse"]["method"] == "alt"      # /kaggle/input/<slug>
    assert res["data_dir"]["method"] == "alt"
    assert res["p1_data"]["method"] in ("primary", "glob")
    assert res["train_model"]["method"] == "glob" and res["serve_model"]["method"] == "glob"


def test_b2_wheelhouse_under_unexpected_name_found_by_vllm_glob(tmp_path):
    r = tmp_path / "input"
    for i in range(35):
        touch(r / "weird/whl" / f"p{i}-1-py3-none-any.whl")
    touch(r / "weird/whl/vllm-0.19.1-x.whl")
    f = I.find_input("wheelhouse", r)
    assert f["method"] == "glob" and Path(f["path"]) == r / "weird/whl"


@pytest.mark.parametrize("layout", ["nested", "flat"])
def test_c_model_path_case_differs(tmp_path, layout):
    # 대소문자: Transformers vs transformers, 슬러그 폴더 이름의 대문자
    r, p = make_root(tmp_path, layout, train_case="Transformers")
    # 모델 슬러그 디렉터리 이름 자체를 대문자로 바꾼 두 번째 루트
    res, problems = I.resolve_all(r)
    assert problems == []
    assert os.path.samefile(res["train_model"]["path"], p["tr"])
    # 대소문자 구분 FS(Linux, Kaggle)에서는 glob, 구분하지 않는 FS(macOS)에서는 primary 가 그대로 열린다
    assert res["train_model"]["method"] == ("primary" if (CASE_INSENSITIVE_FS and layout == "nested") else "glob")


def test_c2_model_slug_uppercase_dir(tmp_path):
    r = tmp_path / "input"
    d = r / "models/google/Gemma-4/Transformers/Gemma-4-31B-IT-QAT-Q4_0-Unquantized/2"
    touch(d / "config.json", "{}")
    f = I.find_input("train_model", r)
    assert os.path.samefile(f["path"], d) and f["method"] == ("primary" if CASE_INSENSITIVE_FS else "glob")
    # glob 단계 자체(대소문자 무시)는 FS 와 무관하게 직접 검증
    import time
    cands = I._glob_candidates("train_model", str(r), time.time() + 20)
    assert [Path(c) for c in cands] == [d]


def test_p1_data_requires_peft_wheel_next_to_train_jsonl(tmp_path):
    r = tmp_path / "input"
    touch(r / "a/train.jsonl")                # peft 휠 없음 -> 제외
    touch(r / "b/train.jsonl")
    touch(r / "b" / I.PEFT_WHL)
    f = I.find_input("p1_data", r)
    assert Path(f["path"]) == r / "b" and f["method"] == "glob"


@pytest.mark.parametrize("kind,skipkw", [("wheelhouse", "wheelhouse"), ("p1_data", "p1_data"), ("train_model", "train_model"),
                                         ("serve_model", "serve_model"), ("data_dir", "data_dir")])
def test_d_missing_one_kind_not_found_with_kind_in_reason(tmp_path, kind, skipkw):
    r, _ = make_root(tmp_path, "nested", skip=(skipkw,))
    res, problems = I.resolve_all(r)
    assert res[kind]["path"] is None
    assert any(p == f"not found: {kind}; see S0_diag tree" for p in problems), problems
    assert [k for k in I.KINDS if res[k]["path"] is None] == [kind]


@pytest.mark.parametrize("n", [0, 29])
def test_e_wheel_count_below_30_aborts_before_pip(tmp_path, n):
    # find_input 은 vllm 휠이 있으면 찾지만, 가드가 30 미만을 막는다. (n 개 + vllm 1개 = n+1 개 중 n+1 < 30 이어야 하므로 vllm 포함 총수로 맞춘다)
    r = tmp_path / "input"
    wh = r / "datasets/metric/gemma-4-developer-agent-wheelhouse"
    for i in range(n):
        touch(wh / f"pkg{i}-1-py3-none-any.whl")
    if n:
        pass
    wh.mkdir(parents=True, exist_ok=True)
    assert I._count_whl(wh) == n
    cnt, problem = I.wheel_guard(wh)
    assert cnt == n and problem and "30" in problem
    # 경로 자체는 primary 로 못 찾는다(0개) / 29개면 primary 는 통과해도 가드가 막는다 -> resolve_all 이 problem 을 낸다
    res, problems = I.resolve_all(r)
    assert any("wheelhouse" in p and "pip 호출 전 중단" in p for p in problems) or res["wheelhouse"]["path"] is None
    # 실제 커널을 DRYRUN 으로 돌려 pip 가 한 번도 불리지 않고 ABORT 하는지 확인
    work = tmp_path / "work"
    env = dict(os.environ, LORA_P1_DRYRUN="1", LORA_P1_INPUT_ROOT=str(r), LORA_P1_WORKDIR=str(work), LORA_P1_DATASET_DIR=str(tmp_path),
               LORA_P1_DATA_DIR=str(tmp_path), PIP_NO_INDEX="1")
    kernel = ROOT / "kernels/lora_p1/lora_p1.py"
    if not kernel.exists():
        pytest.skip("kernel not generated")
    proc = subprocess.run([sys.executable, str(kernel)], env=env, capture_output=True, text=True, timeout=120)
    meta = json.loads((work / "run_meta.json").read_text())
    assert meta["final"].startswith("ABORT S1:"), meta["final"]
    assert "installing_wheels" not in meta["stages"]["S1_env"]          # 휠 설치 단계에 들어가지 않음
    assert "pip_peft_accelerate_rc" not in meta["stages"]["S1_env"]      # peft/accelerate pip 도 안 불림
    assert "S0_diag" in meta and meta["S0_diag"]["input_tree"]
    assert "resolved" in meta
    assert "FINISH: ABORT S1" in proc.stdout


def test_e2_wheel_count_30_passes_guard(tmp_path):
    wh = tmp_path / "w"
    for i in range(30):
        touch(wh / f"p{i}-1-py3-none-any.whl")
    assert I.wheel_guard(wh) == (30, None)


def test_pip_cmd_guard_rejects_bare_install():
    for bad in (["install"], ["install", "-q"], ["install", "-q", "--no-index", "--no-deps"], ["install", "--no-index", "--force-reinstall"]):
        with pytest.raises(RuntimeError):
            I.build_pip_cmd(bad, "python")
    assert I.build_pip_cmd(["install", "-q", "--no-index", "a-1-py3-none-any.whl"], "py")[-1].endswith(".whl")
    assert I.build_pip_cmd(["list", "--format=freeze"], "py") == ["py", "-m", "pip", "list", "--format=freeze"]


def test_kernel_has_zero_bare_pip_call_paths():
    """커널 소스에서 pip 호출 경로는 (1) pip() 헬퍼(build_pip_cmd 가드) (2) pip list 뿐이고, 모든 install 호출은 whl 인자를 넘긴다."""
    k = ROOT / "kernels/lora_p1/lora_p1.py"
    if not k.exists():
        pytest.skip("kernel not generated")
    text = k.read_text()
    # subprocess 로 pip 를 직접 부르는 곳(리터럴 "pip" 문자열 + subprocess/run_text) 은 pip list 하나뿐
    direct = re.findall(r'^[^#\n]*"-m",\s*"pip"[^\n]*$', text, re.M)
    direct = [d for d in direct if "build_pip_cmd" not in d and "def " not in d and "_ = '" not in d]
    assert all('"list"' in d for d in direct if "run_text" in d or "subprocess" in d), direct
    assert not any('"install"' in d for d in direct), direct
    # pip() 헬퍼가 가드 함수를 통한다
    m = re.search(r"def pip\(.*?\n(?:    .*\n)+", text)
    assert m and "P.build_pip_cmd(" in m.group(0)
    # pip install 호출 지점: 휠 인자(*wheels, *offline_whls)가 있는 것만
    calls = re.findall(r'(?<![\w.])pip\(([^\n]*)\)', text)
    inst = [c for c in calls if '"install"' in c or "*pip_args" in c]
    assert len(inst) == 2 and all(("*wheels" in c) or ("*offline_whls" in c) for c in inst), inst
    # 문자열로 만든 install 명령(os.system 등) 없음
    assert "os.system" not in text and "shell=True" not in text


def test_diag_tree_limits(tmp_path):
    r = tmp_path / "input"
    for a in range(30):                       # 디렉터리 30개(한 디렉터리에서 10개까지만 이름 출력)
        for b in range(3):
            for c in range(3):
                for d in range(3):
                    touch(r / f"d{a:02d}/e{b}/f{c}/g{d}/x.txt")
    lines, info = I.diag_tree(r, max_depth=4, max_names=10, max_lines=2000)
    assert len(lines) <= 2000
    assert lines[0].endswith("[30 entries]")
    top = [ln for ln in lines if ln.startswith("  ") and not ln.startswith("    ")]
    assert len([t for t in top if t.strip().endswith("entries]")]) == 10     # 최상위 이름 10개 제한
    assert any("... +20 more" in ln for ln in lines)
    assert not any(ln.strip() == "x.txt" for ln in lines)                    # 깊이 5 이상은 기록 안 함(g*/ 아래)
    assert info["walk_timeout"] is False
    # 줄 수 상한
    lines2, info2 = I.diag_tree(r, max_depth=4, max_names=10, max_lines=15)
    assert len(lines2) == 15 and info2["truncated_lines"] is True


def test_diag_tree_walk_timeout_flag(tmp_path):
    r = tmp_path / "input"
    touch(r / "a/b/x")
    lines, info = I.diag_tree(r, deadline_s=-1)     # 이미 시간 초과
    assert info["walk_timeout"] is True


def test_diag_tree_missing_root_does_not_raise(tmp_path):
    lines, info = I.diag_tree(tmp_path / "nope")
    assert info["exists"] is False and lines


def test_diag_tree_depth4_names_shown_depth5_not(tmp_path):
    r = tmp_path / "input"
    touch(r / "datasets/metric/slug/x.whl")                       # x.whl = 깊이 4
    touch(r / "models/google/gemma-4/Transformers/deep/y.txt")    # Transformers/ = 깊이 4, deep = 깊이 5
    lines, _ = I.diag_tree(r, max_depth=4)
    stripped = [ln.strip() for ln in lines]
    assert any(ln == "        x.whl" for ln in lines)               # 8칸 들여쓰기 = 깊이 4
    assert any(ln.startswith("Transformers/") for ln in stripped)
    assert not any(ln.startswith("deep") or ln == "y.txt" for ln in stripped)   # 깊이 5 이름은 없음


def test_find_input_glob_timeout_flag(tmp_path):
    res = I.find_input("data_dir", tmp_path / "empty", deadline_s=-1)
    assert res["path"] is None and res["tried"][-1]["timeout"] is True
