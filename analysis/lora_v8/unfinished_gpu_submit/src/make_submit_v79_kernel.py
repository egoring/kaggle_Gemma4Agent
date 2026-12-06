"""make_submit_v79_kernel.py : kernels/submit_v79_lora_v8/ 의 script + metadata 생성 (카드 t_3ade79a2). 파일만 쓴다 — push/제출은 하지 않는다.

src/make_submit_v78_kernel.py(그 파일은 고치지 않는다)와 같은 구조다: 텍스트 파일은 문자열로 내장하고, adapters/ 아래 파일은 내장하지 않고 kernel_sources 로 마운트된
LoRA v8 TPU 학습 커널(weense/gemma4-lora-v8-tpu-train) 출력의 `ckpt_final/` 에서 읽는다. 복사 전에 sha256 을 기대값과 대조하고, 다르면 RuntimeError(zip 을 쓰지 않는다).
v78 과 다른 점: 어댑터 sha 두 개를 코드에 박지 않고 인자로 받는다(학습이 끝나야 정해진다). 자리표시자(기본값)나 형식이 틀린 sha 면 아무것도 쓰지 않고 종료 코드 2.
번들 폴더(submissions/v79_lora_v8/, 어댑터 포함; src/make_v79_bundle.py)의 adapters/ 파일 sha 가 인자와 같아야 하고, 폴더에서 다시 만든 결정적 zip 의 sha 가 EXPECTED 다.
커밋된/만들어 둔 submissions/v79_lora_v8.zip 이 있으면 그 sha 와 같아야 한다(없으면 건너뜀: zip 은 학습 뒤에 만든다).
사용: python3 -B src/make_submit_v79_kernel.py --adapter-sha <sha> --config-sha <sha> [--bundle-dir D] [--out-root R] [--tpu-kernel-id weense/gemma4-lora-v8-tpu-train]
"""
import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = "v79_lora_v8"
TPU_KERNEL_ID = "weense/gemma4-lora-v8-tpu-train"
SRC_SUBDIR = "ckpt_final"
KID = "weense/gemma4-agent-submit-v79-lora-v8"
KNAME = "submit_v79_lora_v8"
PLACEHOLDER = "PLACEHOLDER_ADAPTER_SHA_UNKNOWN_UNTIL_TRAINING_IS_DONE"


def valid_sha(x) -> bool:
    return isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)


def det_zip(files: dict) -> bytes:
    """노트북이 쓰는 것과 같은 결정적 zip (이름 정렬, 1980-01-01, create_system 3, 0o644, DEFLATED)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in sorted(files.items()):
            i = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            i.compress_type = zipfile.ZIP_DEFLATED
            i.create_system = 3
            i.external_attr = 0o644 << 16
            z.writestr(i, data if isinstance(data, bytes) else data.encode("utf-8"))
    return buf.getvalue()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--adapter-sha", default=PLACEHOLDER, help="sha256 of ckpt_final/adapter_model.safetensors (known after training)")
    ap.add_argument("--config-sha", default=PLACEHOLDER, help="sha256 of ckpt_final/adapter_config.json")
    ap.add_argument("--bundle-dir", type=Path, default=ROOT / "submissions" / BUNDLE)
    ap.add_argument("--out-root", type=Path, default=ROOT / "kernels")
    ap.add_argument("--tpu-kernel-id", default=TPU_KERNEL_ID)
    ap.add_argument("--zip", type=Path, default=ROOT / "submissions" / f"{BUNDLE}.zip", help="if this file exists its sha256 must equal the rebuilt zip's")
    a = ap.parse_args(argv)
    if not (valid_sha(a.adapter_sha) and valid_sha(a.config_sha)):
        print("ABORT: --adapter-sha and --config-sha must be 64 lowercase hex sha256 values (the defaults are placeholders); nothing written")
        return 2
    pinned = {"adapters/main_lora/adapter_model.safetensors": a.adapter_sha, "adapters/main_lora/adapter_config.json": a.config_sha}
    d = a.bundle_dir
    all_files = [p for p in sorted(d.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    rel = lambda p: str(p.relative_to(d))  # noqa: E731
    adapters = {rel(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in all_files if p.relative_to(d).parts[0] == "adapters"}
    if adapters != pinned:
        print(f"ABORT: bundle adapters {adapters} != pinned {pinned}; nothing written")
        return 1
    files = {rel(p): p.read_bytes().decode("utf-8") for p in all_files if rel(p) not in adapters}
    full = {rel(p): p.read_bytes() for p in all_files}
    expected = hashlib.sha256(det_zip(full)).hexdigest()
    if a.zip.exists():
        committed = hashlib.sha256(a.zip.read_bytes()).hexdigest()
        if expected != committed:
            print(f"ABORT: rebuilt zip sha {expected} != {a.zip} sha {committed}; nothing written")
            return 1
    body = "{\n" + "".join(f"    {k!r}: {v!r},\n" for k, v in files.items()) + "}"
    slug = a.tpu_kernel_id.split("/")[-1]
    size = sum((d / k).stat().st_size for k in adapters if k.endswith(".safetensors"))
    src = '''# Gemma4 Agent submit: __BUNDLE__ (v10_temp10 + LoRA v8 ckpt_final adapter `main_lora`, rank 32)
#
# Sources: bundle text files are v10_temp10 (public Budget-Fit single agent bundle, Apache-2.0, see NOTICE.md) + `adapter: main_lora` in agent.yaml.
# The adapter (LoRA v8 = v7 recipe, training trajectories filtered to calls_total <= 28; TPU-trained by our kernel __TPU__, checkpoint __SUBDIR__) is NOT embedded (__SIZE__ B): it is read from the kernel_sources mount
# and its sha256 is checked before anything is written.
#
# Writes only /kaggle/working/submission.zip (deterministic zip) and checks its sha256.
import glob, hashlib, zipfile, os

EXPECTED = "__SHA__"
FILES = %s

ADAPTERS = %r  # bundle-relative path -> expected sha256 (the files are read from the kernel_sources input)
SLUG = "__SLUG__"
SUBDIR = "__SUBDIR__"


def find_adapter(rel):
    # known mount first (/kaggle/input/notebooks/weense/<slug>/ckpt_final/<file>), then globs. Only a file whose sha256 equals the
    # expected value is accepted (the same output also holds other checkpoints with other sha256 values).
    name = rel.split("/")[-1]
    steps = (
        lambda: [p for p in ("/kaggle/input/notebooks/weense/" + SLUG + "/" + SUBDIR + "/" + name, "/kaggle/input/" + SLUG + "/" + SUBDIR + "/" + name) if os.path.isfile(p)],
        lambda: sorted(glob.glob("/kaggle/input/notebooks/**/" + SUBDIR + "/" + name, recursive=True)),
        lambda: sorted(glob.glob("/kaggle/input/**/" + SUBDIR + "/" + name, recursive=True)),
    )
    seen = []
    for step in steps:
        for p in step():
            got = hashlib.sha256(open(p, "rb").read()).hexdigest()
            seen.append((p, got))
            if got == ADAPTERS[rel]:
                return p
    top = sorted(os.listdir("/kaggle/input")) if os.path.isdir("/kaggle/input") else None
    raise RuntimeError(f"adapter {rel}: no candidate with expected sha256 {ADAPTERS[rel]} (candidates={seen}; /kaggle/input={top})")


BIN = {}
for rel in sorted(ADAPTERS):
    p = find_adapter(rel)
    BIN[rel] = open(p, "rb").read()
    print("adapter", rel, "<-", p, len(BIN[rel]), "bytes sha256 OK")

out = "/kaggle/working/submission.zip"
os.makedirs("/kaggle/working", exist_ok=True)
with zipfile.ZipFile(out, "w") as z:
    for name, text in sorted({**FILES, **BIN}.items()):
        i = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        i.compress_type = zipfile.ZIP_DEFLATED
        i.create_system = 3
        i.external_attr = 0o644 << 16
        z.writestr(i, text if isinstance(text, bytes) else text.encode("utf-8"))
b = open(out, "rb").read()
sha = hashlib.sha256(b).hexdigest()
print("submission.zip", len(b), "bytes sha256", sha)
if sha != EXPECTED:
    raise RuntimeError(f"sha256 mismatch: {sha} != {EXPECTED}")
print("sha256 OK; /kaggle/working:", os.listdir("/kaggle/working"))
''' % (body, adapters)
    src = (src.replace("__SHA__", expected).replace("__BUNDLE__", BUNDLE).replace("__TPU__", a.tpu_kernel_id).replace("__SUBDIR__", SRC_SUBDIR)
           .replace("__SLUG__", slug).replace("__SIZE__", f"{size:,}"))
    k = a.out_root / KNAME
    k.mkdir(parents=True, exist_ok=True)
    (k / f"{KNAME}.py").write_text(src)
    json.dump({
        "id": KID, "title": KID.split("/")[-1], "code_file": f"{KNAME}.py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": False, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": [], "competition_sources": ["gemma-4-developer-agent"], "kernel_sources": [a.tpu_kernel_id], "model_sources": [],
    }, open(k / "kernel-metadata.json", "w"), indent=2)
    print("wrote", k, "py sha256", hashlib.sha256((k / f"{KNAME}.py").read_bytes()).hexdigest(), "expected zip sha256", expected)
    return 0


if __name__ == "__main__":
    sys.exit(main())
