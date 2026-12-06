"""tests/v79_tools30/test_v79_tools30.py — bundle submissions/v79_lora_v7_tools30 and notebook kernels/submit_v79_lora_v7_tools30 (kanban t_9cc044d6).
CPU only, no Kaggle, no push, no submission. Run: python3 -m pytest tests/v79_tools30 -q
"""
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V78, V79 = ROOT / "submissions" / "v78_lora_v7", ROOT / "submissions" / "v79_lora_v7_tools30"
V78_ZIP_SHA = "c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e"
ADAPTER = {"adapters/main_lora/adapter_model.safetensors": "2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478",
           "adapters/main_lora/adapter_config.json": "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837"}
KDIR = ROOT / "kernels" / "submit_v79_lora_v7_tools30"
needs_adapter = pytest.mark.skipif(not (V79 / "adapters" / "main_lora" / "adapter_model.safetensors").exists(), reason="adapter files are git-ignored")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def py(*args):
    return subprocess.run([sys.executable, "-B", *map(str, args)], cwd=ROOT, capture_output=True, text=True)


def test_diff_is_exactly_one_line():
    r = subprocess.run(["diff", "-r", str(V78), str(V79)], capture_output=True, text=True)
    assert r.returncode == 1
    assert r.stdout.splitlines() == [f"diff -r {V78}/eval_config.yaml {V79}/eval_config.yaml", "3c3", "<   max_tool_calls: 28", "---", ">   max_tool_calls: 30"]


@needs_adapter
def test_adapters_same_as_v78():
    for rel, want in ADAPTER.items():
        assert sha(V79 / rel) == want and sha(V78 / rel) == want


def test_eval_config_has_max_time_and_no_agents_md():
    t = (V79 / "eval_config.yaml").read_text()
    assert "max_time_minutes: 8" in t and "max_tool_calls: 30" in t
    assert not [p for p in V79.rglob("*") if p.name == "AGENTS.md"]


def test_changes_md_and_gitignore():
    ch = (ROOT / "submissions" / "v79_lora_v7_tools30.CHANGES.md").read_text()
    assert ch.splitlines()[0].startswith("기준 v78_lora_v7(zip c3e67d79)") and "max_tool_calls 28→30" in ch and "t_582015dc" in ch
    assert "기준: v78_lora_v7" in ch and "제출 금지" in ch
    assert "submissions/v79_lora_v7_tools30/adapters/" in (ROOT / ".gitignore").read_text().splitlines()


@needs_adapter
def test_zip_deterministic_and_v78_regression(tmp_path):
    out = []
    for i, (d, name) in enumerate([(V79, "a"), (V79, "b"), (V78, "c")]):
        z = tmp_path / f"{name}.zip"
        r = py("src/build_zip.py", d, z)
        assert r.returncode == 0, r.stderr
        out.append(sha(z))
    assert out[0] == out[1] == sha(ROOT / "submissions" / "v79_lora_v7_tools30.zip")
    assert out[2] == V78_ZIP_SHA == sha(ROOT / "submissions" / "v78_lora_v7.zip")
    assert out[0] != V78_ZIP_SHA
    with zipfile.ZipFile(ROOT / "submissions" / "v79_lora_v7_tools30.zip") as z:
        names = sorted(z.namelist())
        assert len(names) == 6 and not [n for n in names if n.endswith("AGENTS.md")]
        assert b"max_tool_calls: 30" in z.read("eval_config.yaml")


@needs_adapter
def test_v78_generator_regenerates_same_bytes():
    files = [ROOT / "kernels" / "submit_v78_lora_v7" / n for n in ("submit_v78_lora_v7.py", "kernel-metadata.json")]
    before = [f.read_bytes() for f in files]
    r = py("src/make_submit_v78_kernel.py")
    assert r.returncode == 0, r.stderr
    assert [f.read_bytes() for f in files] == before


@needs_adapter
def test_v79_generator_output_and_metadata():
    files = [KDIR / "submit_v79_lora_v7_tools30.py", KDIR / "kernel-metadata.json"]
    before = [f.read_bytes() for f in files]
    r = py("src/make_submit_v79_tools30_kernel.py")
    assert r.returncode == 0, r.stderr
    assert [f.read_bytes() for f in files] == before            # regeneration is byte-identical
    m = json.loads((KDIR / "kernel-metadata.json").read_text())
    assert m["id"] == "weense/gemma4-agent-submit-v79-lora-v7-tools30" and m["kernel_sources"] == ["weense/gemma4-lora-v7-tpu-train"]
    assert m["competition_sources"] == ["gemma-4-developer-agent"] and m["is_private"] is True
    assert m["enable_gpu"] is False and m["enable_tpu"] is False and m["enable_internet"] is False
    src = files[0].read_text()
    assert f'EXPECTED = "{sha(ROOT / "submissions" / "v79_lora_v7_tools30.zip")}"' in src
    assert "max_tool_calls: 30" in src


@needs_adapter
def test_notebook_dryrun_normal_and_tamper():
    r = subprocess.run(["bash", "analysis/claude_1115/v79_notebook_dryrun.sh"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]
    for t in ("test 1 PASS", "test 2 PASS", "test 3 PASS", "DRYRUN PASS"):
        assert t in r.stdout
