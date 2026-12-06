"""make_audit_kernel.py : kernels/audit_sandbox/ (kanban t_621917c8) 와 kernels/audit_cause/ (t_9ad31838) 생성. 파일만 만든다 — push·GPU 는 하지 않는다.

모드: (기본) audit_sandbox, `--mode cause` audit_cause.
abv2 커널과 같은 metadata(docker_image, wheelhouse, competition_sources, enable_internet=false)에서 enable_gpu=false,
machine_shape 없음, model_sources 없음만 다르다. 입력 경로 탐색·S0 진단 트리는 src/lora_p1/inputs.py 를 그대로 내장한다.
cause 모드는 대상 과제 집합 configs/audit_cause_S.txt 를 내장한다. 결정적: 같은 입력이면 출력 바이트가 같다.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "kernels" / "audit_sandbox"
OUT_DIR_CAUSE = ROOT / "kernels" / "audit_cause"
ABV2_META = ROOT / "kernels" / "abv2_v9v10" / "kernel-metadata.json"
S_FILE = ROOT / "configs" / "audit_cause_S.txt"

MODES = {
    "sandbox": {"id": "weense/gemma4-audit-sandbox", "title": "gemma4-audit-sandbox", "code_file": "audit_sandbox.py", "out": OUT_DIR},
    "cause": {"id": "weense/gemma4-audit-cause", "title": "gemma4-audit-cause", "code_file": "audit_cause.py", "out": OUT_DIR_CAUSE},
}


def build(mode="sandbox"):
    m = MODES[mode]
    inputs_src = (ROOT / "src" / "lora_p1" / "inputs.py").read_text(encoding="utf-8")
    lib_src = (ROOT / "src" / "audit" / "audit_lib.py").read_text(encoding="utf-8")
    if mode == "sandbox":
        tpl = (ROOT / "src" / "audit" / "audit_template.py").read_text(encoding="utf-8")
        src = tpl.replace("__SRC_INPUTS__", repr(inputs_src)).replace("__SRC_LIB__", repr(lib_src))
    else:
        tpl = (ROOT / "src" / "audit" / "cause_template.py").read_text(encoding="utf-8")
        cause_src = (ROOT / "src" / "audit" / "cause_lib.py").read_text(encoding="utf-8")
        s_ids = [x.strip() for x in S_FILE.read_text(encoding="utf-8").splitlines() if x.strip()]
        src = (tpl.replace("__SRC_INPUTS__", repr(inputs_src)).replace("__SRC_LIB__", repr(lib_src))
               .replace("__SRC_CAUSE__", repr(cause_src)).replace("__S_IDS__", repr(s_ids)))
    ab = json.loads(ABV2_META.read_text(encoding="utf-8"))
    meta = {
        "id": m["id"],
        "title": m["title"],
        "code_file": m["code_file"],
        "language": "python",
        "kernel_type": "script",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": False,
        "dataset_sources": ab["dataset_sources"],
        "competition_sources": ab["competition_sources"],
        "kernel_sources": [],
        "docker_image": ab["docker_image"],
    }
    return src, meta


def main(out_dir=None, mode="sandbox"):
    src, meta = build(mode)
    out_dir = Path(out_dir) if out_dir else MODES[mode]["out"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / MODES[mode]["code_file"]).write_text(src, encoding="utf-8")
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("wrote", out_dir, len(src), "bytes", "py sha256", hashlib.sha256(src.encode()).hexdigest())


if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    mode = "sandbox"
    if "--mode" in args:
        k = args.index("--mode")
        mode = args[k + 1]
        del args[k:k + 2]
    main(Path(args[0]) if args else None, mode)
