"""tests/lora_v8/test_submit_v79.py — bundle submissions/v79_lora_v8 and the submit notebook kernels/submit_v79_lora_v8 (kanban t_3ade79a2). CPU only, no Kaggle, no push, no submission.
The v8 adapter does not exist yet (training not done): the LoRA v7 adapter (outputs/lora_v7/ckpt_final, the v78 pins) plays its role as a STAND-IN in scratch folders; real submissions/v79_lora_v8 is only checked for its text part.
Notebook DRYRUN = the generated script with `/kaggle/` rewritten to a scratch root, three layouts as in analysis/claude_1115/v78_notebook_dryrun.sh:
  zip path 1) known mount + decoy checkpoint  2) other folder name (glob path) + decoy  -> sha OK, output zip sha == expected       sha-failure path 3) ckpt_final holds another checkpoint's files -> RuntimeError, no zip.
Run: python3 -m pytest tests/lora_v8/test_submit_v79.py -q
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import make_v79_bundle as MB  # noqa: E402
import make_submit_v79_kernel as MS  # noqa: E402

V7 = ROOT / "outputs" / "lora_v7"
PIN_SAFE = "2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478"       # v78 pins (LoRA v7 ckpt_final): the stand-in adapter
PIN_CONF = "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837"
needs_v7 = pytest.mark.skipif(not (V7 / "ckpt_final" / "adapter_model.safetensors").exists() or not (V7 / "ckpt_06000" / "adapter_model.safetensors").exists(), reason="LoRA v7 outputs missing")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(mod, *args):
    return subprocess.run([sys.executable, "-B", str(ROOT / "src" / mod), *map(str, args)], cwd=ROOT, capture_output=True, text=True)


@pytest.fixture
def bundle(tmp_path):
    d = tmp_path / "v79"
    r = run("make_v79_bundle.py", "--dst", d, "--adapter-dir", V7 / "ckpt_final", "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF)
    assert r.returncode == 0, r.stdout + r.stderr
    return d


# ------------------------------------------------------------------------------------------------ the real bundle folder (text part)
def test_real_bundle_text_part_is_v10_plus_one_line():
    d = ROOT / "submissions" / "v79_lora_v8"
    v10 = ROOT / "submissions" / "v10_temp10"
    assert d.is_dir() and MB.text_part_matches(d)
    diff = subprocess.run(["diff", "-r", str(v10), str(d)], capture_output=True, text=True).stdout
    assert diff.splitlines() == [f"diff -r {v10}/agent.yaml {d}/agent.yaml", "2a3", "> adapter: main_lora"]
    assert (d / "agent.yaml").read_text().count("adapter: main_lora\n") == 1
    ch = (ROOT / "submissions" / "v79_lora_v8.CHANGES.md").read_text()
    assert "기준: v78_lora_v7" in ch and "어댑터" in ch and "calls_total ≤ 28" in ch and "제출 금지" in ch
    gi = (ROOT / ".gitignore").read_text().splitlines()
    assert "submissions/v79_lora_v8/adapters/" in gi


# ------------------------------------------------------------------------------------------------ bundle generator
@needs_v7
def test_bundle_stand_in_build_and_refusals(tmp_path, bundle):
    assert MB.text_part_matches(bundle)
    ad = bundle / "adapters" / "main_lora"
    assert sha(ad / "adapter_model.safetensors") == PIN_SAFE and sha(ad / "adapter_config.json") == PIN_CONF
    r = run("make_v79_bundle.py", "--dst", bundle)                                            # existing bundle is never modified
    assert r.returncode == 1 and "already exists" in r.stdout
    r = run("make_v79_bundle.py", "--dst", bundle, "--adapter-dir", V7 / "ckpt_final", "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF)
    assert r.returncode == 1 and "adapters already exists" in r.stdout
    # placeholder / malformed sha: exit 2, nothing written
    for extra in ([], ["--adapter-sha", PIN_SAFE], ["--adapter-sha", "abc", "--config-sha", PIN_CONF], ["--adapter-sha", PIN_SAFE.upper(), "--config-sha", PIN_CONF]):
        d = tmp_path / ("x%d" % len(list(tmp_path.iterdir())))
        r = run("make_v79_bundle.py", "--dst", d, "--adapter-dir", V7 / "ckpt_final", *extra)
        assert r.returncode == 2 and not d.exists(), (extra, r.stdout)
    # wrong sha (the decoy checkpoint's file): exit 1 and nothing is copied / created
    d = tmp_path / "wrong"
    r = run("make_v79_bundle.py", "--dst", d, "--adapter-dir", V7 / "ckpt_06000", "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF)
    assert r.returncode == 1 and "!= expected" in r.stdout and not d.exists()
    # two-step: text part first, adapters later; a changed text part is refused
    d = tmp_path / "two"
    assert run("make_v79_bundle.py", "--dst", d).returncode == 0 and not (d / "adapters").exists()
    assert run("make_v79_bundle.py", "--dst", d, "--adapter-dir", V7 / "ckpt_final", "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF).returncode == 0
    assert (d / "adapters" / "main_lora" / "adapter_model.safetensors").is_file()
    d2 = tmp_path / "two_changed"
    run("make_v79_bundle.py", "--dst", d2)
    (d2 / "prompts" / "system.md").write_text("changed")
    r = run("make_v79_bundle.py", "--dst", d2, "--adapter-dir", V7 / "ckpt_final", "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF)
    assert r.returncode == 1 and "differs" in r.stdout and not (d2 / "adapters").exists()


# ------------------------------------------------------------------------------------------------ notebook generator
@needs_v7
def test_notebook_generator_refusals_and_determinism(tmp_path, bundle):
    args = ["--bundle-dir", bundle, "--zip", tmp_path / "none.zip"]
    for extra in ([], ["--adapter-sha", PIN_SAFE], ["--adapter-sha", MS.PLACEHOLDER, "--config-sha", PIN_CONF], ["--adapter-sha", "zz", "--config-sha", PIN_CONF]):
        out = tmp_path / ("o%d" % len(list(tmp_path.iterdir())))
        r = run("make_submit_v79_kernel.py", *args, "--out-root", out, *extra)
        assert r.returncode == 2 and not out.exists(), (extra, r.stdout)
    out = tmp_path / "wrongpin"                                                               # pins that are not the bundle's files: exit 1, nothing written
    r = run("make_submit_v79_kernel.py", *args, "--out-root", out, "--adapter-sha", "0" * 64, "--config-sha", PIN_CONF)
    assert r.returncode == 1 and "bundle adapters" in r.stdout and not out.exists()
    a, b = tmp_path / "a", tmp_path / "b"
    for o in (a, b):
        r = run("make_submit_v79_kernel.py", *args, "--out-root", o, "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF)
        assert r.returncode == 0, r.stdout + r.stderr
    for f in ("submit_v79_lora_v8.py", "kernel-metadata.json"):
        assert sha(a / "submit_v79_lora_v8" / f) == sha(b / "submit_v79_lora_v8" / f)
    meta = json.loads((a / "submit_v79_lora_v8" / "kernel-metadata.json").read_text())
    assert meta["id"] == "weense/gemma4-agent-submit-v79-lora-v8" and meta["kernel_sources"] == ["weense/gemma4-lora-v8-tpu-train"] and meta["code_file"] == "submit_v79_lora_v8.py"
    assert meta["is_private"] is True and meta["enable_internet"] is False and meta["enable_gpu"] is False and meta["enable_tpu"] is False and meta["competition_sources"] == ["gemma-4-developer-agent"]
    # EXPECTED = sha of the deterministic zip of the bundle folder (src/build_zip.py) ; a zip file that differs is refused
    z = tmp_path / "b.zip"
    assert subprocess.run([sys.executable, "-B", str(ROOT / "src" / "build_zip.py"), str(bundle), str(z)], cwd=ROOT, capture_output=True).returncode == 0
    assert f'EXPECTED = "{sha(z)}"' in (a / "submit_v79_lora_v8" / "submit_v79_lora_v8.py").read_text()
    out = tmp_path / "zipok"
    assert run("make_submit_v79_kernel.py", "--bundle-dir", bundle, "--zip", z, "--out-root", out, "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF).returncode == 0
    z2 = tmp_path / "bad.zip"
    z2.write_bytes(z.read_bytes() + b"x")
    out = tmp_path / "zipbad"
    r = run("make_submit_v79_kernel.py", "--bundle-dir", bundle, "--zip", z2, "--out-root", out, "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF)
    assert r.returncode == 1 and "rebuilt zip sha" in r.stdout and not out.exists()
    # the v78 generator and its notebook are untouched (still the v7 pins / v7 trainer)
    old = (ROOT / "kernels" / "submit_v78_lora_v7" / "submit_v78_lora_v7.py").read_text()
    assert "gemma4-lora-v7-tpu-train" in old and "gemma4-lora-v8" not in old


# ------------------------------------------------------------------------------------------------ notebook DRYRUN (mock /kaggle)
def _gen_notebook(tmp_path, bundle):
    out = tmp_path / "nb"
    r = run("make_submit_v79_kernel.py", "--bundle-dir", bundle, "--zip", tmp_path / "none.zip", "--out-root", out, "--adapter-sha", PIN_SAFE, "--config-sha", PIN_CONF)
    assert r.returncode == 0, r.stdout + r.stderr
    py = out / "submit_v79_lora_v8" / "submit_v79_lora_v8.py"
    expected = next(ln.split('"')[1] for ln in py.read_text().splitlines() if ln.startswith("EXPECTED = "))
    return py, expected


def _mock_run(py, root):
    (root / "run.py").write_text(py.read_text().replace("/kaggle/", f"{root}/kaggle/"))
    return subprocess.run([sys.executable, "-B", str(root / "run.py")], capture_output=True, text=True)


@needs_v7
@pytest.mark.parametrize("folder", ["gemma4-lora-v8-tpu-train", "other/sub"])
def test_notebook_dryrun_zip_path(tmp_path, bundle, folder):
    py, expected = _gen_notebook(tmp_path, bundle)
    root = tmp_path / "root"
    base = root / "kaggle" / "input" / "notebooks" / "weense" / folder
    (root / "kaggle" / "working").mkdir(parents=True)
    for ck in ("ckpt_final", "ckpt_06000"):                                                # the decoy checkpoint sits next to it
        (base / ck).mkdir(parents=True)
        for f in (V7 / ck).iterdir():
            shutil.copy2(f, base / ck / f.name)
    r = _mock_run(py, root)
    assert r.returncode == 0, r.stderr[-1500:]
    z = root / "kaggle" / "working" / "submission.zip"
    assert sha(z) == expected and "sha256 OK" in r.stdout
    zbuild = tmp_path / "ref.zip"
    subprocess.run([sys.executable, "-B", str(ROOT / "src" / "build_zip.py"), str(bundle), str(zbuild)], cwd=ROOT, capture_output=True)
    assert z.read_bytes() == zbuild.read_bytes()                                           # the notebook writes the same bytes as build_zip.py on the bundle folder


@needs_v7
def test_notebook_dryrun_sha_failure_path(tmp_path, bundle):
    py, expected = _gen_notebook(tmp_path, bundle)
    root = tmp_path / "root"
    base = root / "kaggle" / "input" / "notebooks" / "weense" / "gemma4-lora-v8-tpu-train" / "ckpt_final"
    base.mkdir(parents=True)
    (root / "kaggle" / "working").mkdir(parents=True)
    for f in (V7 / "ckpt_06000").iterdir():                                                # ckpt_final holds another checkpoint's files (sha differs)
        shutil.copy2(f, base / f.name)
    r = _mock_run(py, root)
    assert r.returncode != 0 and "RuntimeError" in r.stderr and "no candidate with expected sha256" in r.stderr
    assert list((root / "kaggle" / "working").iterdir()) == []                              # no zip written
