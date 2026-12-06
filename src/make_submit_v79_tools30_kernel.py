"""make_submit_v79_tools30_kernel.py : kernels/submit_v79_lora_v7_tools30/ 의 script + metadata 생성 (카드 t_9cc044d6). make_submit_v78_kernel.py 의 복사본(바뀐 것: 번들·노트북 id·이름·머리말 주석). 파일만 쓴다 — push/제출은 하지 않는다.

make_submit_kernel.py(v8 방식)와 같은 구조다: 텍스트 파일은 문자열로 내장하고, adapters/ 아래 파일은 내장하지 않고(108,980,640 B) kernel_sources 로 마운트된
LoRA v7 TPU 학습 커널(weense/gemma4-lora-v7-tpu-train) 출력의 `ckpt_final/` 에서 읽는다. 복사 전에 sha256 을 기대값과 대조하고, 다르면 RuntimeError(zip 을 쓰지 않는다).
make_submit_kernel.py 와 다른 점: (1) 어댑터 출처 슬러그·하위 폴더(ckpt_final)·이름(main_lora), (2) 후보에 ckpt_final 등이 섞여도 sha 가 같은 파일만 쓴다,
(3) 실패 시 /kaggle/input 진단 출력, (4) EXPECTED 를 번들 폴더에서 다시 만든 결정적 zip 의 sha 로 계산하고 커밋된 zip 과 같은지 생성 시점에 단언한다.
기존 생성기·번들은 건드리지 않는다.
"""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLE = "v79_lora_v7_tools30"
TPU_KERNEL_ID = "weense/gemma4-lora-v7-tpu-train"
SRC_SUBDIR = "ckpt_final"
# 부모 t_d3916b4f 리뷰가 고정한 ckpt_final 값
PINNED = {
    "adapters/main_lora/adapter_model.safetensors": "2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478",
    "adapters/main_lora/adapter_config.json": "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837",
}
KID = "weense/gemma4-agent-submit-v79-lora-v7-tools30"
KNAME = "submit_v79_lora_v7_tools30"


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


def main() -> int:
    d = ROOT / "submissions" / BUNDLE
    all_files = [p for p in sorted(d.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    rel = lambda p: str(p.relative_to(d))  # noqa: E731
    adapters = {rel(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in all_files if p.relative_to(d).parts[0] == "adapters"}
    assert adapters == PINNED, f"bundle adapters {adapters} != pinned {PINNED}"
    files = {rel(p): p.read_bytes().decode("utf-8") for p in all_files if rel(p) not in adapters}
    # EXPECTED = 폴더에서 다시 만든 결정적 zip 의 sha, 그리고 커밋된 zip 과 같아야 한다.
    full = {rel(p): p.read_bytes() for p in all_files}
    expected = hashlib.sha256(det_zip(full)).hexdigest()
    committed = hashlib.sha256((ROOT / "submissions" / f"{BUNDLE}.zip").read_bytes()).hexdigest()
    assert expected == committed, f"rebuilt zip sha {expected} != committed zip sha {committed}"
    body = "{\n" + "".join(f"    {k!r}: {v!r},\n" for k, v in files.items()) + "}"
    slug = TPU_KERNEL_ID.split("/")[-1]
    src = '''# Gemma4 Agent submit: __BUNDLE__ (v78_lora_v7 = v10_temp10 + LoRA v7 ckpt_final adapter `main_lora` rank 32; only change: eval_config max_tool_calls 28 -> 30)
#
# Sources: bundle text files are v78_lora_v7 (= v10_temp10 public Budget-Fit single agent bundle, Apache-2.0, see NOTICE.md, + `adapter: main_lora` in agent.yaml) with eval_config max_tool_calls 30.
# The adapter (LoRA v7, TPU-trained by our kernel __TPU__, checkpoint __SUBDIR__) is NOT embedded (108,980,640 B): it is read from the kernel_sources mount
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
    # known mount first (/kaggle/input/notebooks/weense/<slug>/ckpt_final/<file>, as seen for gemma4-lora-p1 in v8), then globs. Only a file whose sha256 equals the
    # expected value is accepted (the same output also holds ckpt_final/ and other checkpoints with other sha256 values).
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
    src = src.replace("__SHA__", expected).replace("__BUNDLE__", BUNDLE).replace("__TPU__", TPU_KERNEL_ID).replace("__SUBDIR__", SRC_SUBDIR).replace("__SLUG__", slug)
    k = ROOT / "kernels" / KNAME
    k.mkdir(parents=True, exist_ok=True)
    (k / f"{KNAME}.py").write_text(src)
    json.dump({
        "id": KID,
        "title": KID.split("/")[-1],
        "code_file": f"{KNAME}.py",
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": False,
        "dataset_sources": [],
        "competition_sources": ["gemma-4-developer-agent"],
        "kernel_sources": [TPU_KERNEL_ID],
        "model_sources": [],
    }, open(k / "kernel-metadata.json", "w"), indent=2)
    print("wrote", k, "py sha256", hashlib.sha256((k / f"{KNAME}.py").read_bytes()).hexdigest(), "expected zip sha256", expected)
    return 0


if __name__ == "__main__":
    sys.exit(main())
