"""make_replay_kernel.py : 재생 커널 생성 (kanban t_a935a524 → t_4f86bc00 에서 variant 인수화 — 파일만 만든다. Kaggle push·GPU 금지).

variant (기본 argtrace; 인수 없이 부르면 t_a935a524 출력과 바이트가 같다 — 재생성 sha256 712187e2…a88968):
  argtrace : kernels/replay_argtrace/replay_argtrace.py — 조건 A(원본) / B(백틱 제거), 번들 v9·v10·v16·v17 도구 스키마
  v18      : kernels/replay_v18/replay_v18.py — 조건 A2(원본 재측정) / C(v18_cmdedit system·tools), 위 4개 + tools_v18_cmdedit.json,
             내장 시스템 = data/replay/system_v18_cmdedit.txt, 판정 코드 = analysis/argtrace/replay_v18_lib.py

입력(전부 data/replay/ 아래, gitignore): sites.jsonl (analysis/argtrace/build_sites.py), tools_<bundle>.json·system_<bundle>.txt (analysis/argtrace/dump_tools.py).
출력: kernels/<dir>/{<code_file>, kernel-metadata.json} — 대회 데이터(trace 에서 복원한 대화)가 내장되므로
      kernels/replay_argtrace/, kernels/replay_v18/ 는 .gitignore 대상이고 is_private=true 로만 쓴다. 결정적: 같은 입력이면 출력 바이트가 같다.
내장 코드: analysis/argtrace/{replay_lib.py, vllm_shim.py, vendor/*}, src/lora_p1/inputs.py (v18 은 replay_v18_lib.py 추가).
사용법: python3 src/make_replay_kernel.py [out_dir] [--variant argtrace|v18]
"""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLES = ("v9_budgetfit", "v10_temp10", "v16_navskill", "v17_navskill2")
VARIANTS = {
    "argtrace": dict(out=ROOT / "kernels" / "replay_argtrace", template="src/replay/replay_template.py", code_file="replay_argtrace.py",
                     kernel_id="weense/gemma4-replay-argtrace", title="gemma4-replay-argtrace", bundles=BUNDLES),
    "v18": dict(out=ROOT / "kernels" / "replay_v18", template="src/replay/replay_v18_template.py", code_file="replay_v18.py",
                kernel_id="weense/gemma4-replay-v18", title="gemma4-replay-v18", bundles=BUNDLES + ("v18_cmdedit",)),
}
OUT_DIR = VARIANTS["argtrace"]["out"]


def det_gzip(b: bytes) -> bytes:
    import io
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as g:
        g.write(b)
    return buf.getvalue()


def build(variant="argtrace"):
    v = VARIANTS[variant]
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
    sites = (ROOT / "data/replay/sites.jsonl").read_bytes()
    sites_sha = hashlib.sha256(sites).hexdigest()
    tools = {f"tools_{b}.json": rd(f"data/replay/tools_{b}.json") for b in v["bundles"]}
    vendor = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "analysis/argtrace/vendor").iterdir()) if p.is_file()}
    tpl = rd(v["template"])
    src = (tpl.replace("@@SITES_GZ_B64@@", repr(base64.b64encode(det_gzip(sites)).decode()))
           .replace("@@TOOLS_FILES@@", repr(tools)).replace("@@EMBED_LIB@@", repr(rd("analysis/argtrace/replay_lib.py")))
           .replace("@@EMBED_SHIM@@", repr(rd("analysis/argtrace/vllm_shim.py"))).replace("@@EMBED_VENDOR@@", repr(vendor))
           .replace("@@EMBED_INPUTS@@", repr(rd("src/lora_p1/inputs.py"))).replace("@@SITES_SHA@@", repr(sites_sha)))
    if variant == "v18":
        src = (src.replace("@@EMBED_LIB18@@", repr(rd("analysis/argtrace/replay_v18_lib.py")))
               .replace("@@SYSTEM_V18@@", repr(rd("data/replay/system_v18_cmdedit.txt"))))
    assert "@@" not in src, "치환 안 된 자리표시자"
    meta = {
        "id": v["kernel_id"],
        "title": v["title"],
        "code_file": v["code_file"],
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": True,
        "enable_tpu": False,
        "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"],
        "competition_sources": ["gemma-4-developer-agent"],
        "kernel_sources": [],
        "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"],
        "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, sites_sha


def main(out_dir=None, variant="argtrace"):
    src, meta, sites_sha = build(variant)
    out_dir = Path(out_dir) if out_dir else VARIANTS[variant]["out"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / VARIANTS[variant]["code_file"]).write_text(src, encoding="utf-8")
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("wrote", out_dir, len(src), "bytes; py sha256", hashlib.sha256(src.encode()).hexdigest(), "; sites sha256", sites_sha)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir", nargs="?")
    ap.add_argument("--variant", choices=sorted(VARIANTS), default="argtrace")
    a = ap.parse_args()
    main(a.out_dir, a.variant)
