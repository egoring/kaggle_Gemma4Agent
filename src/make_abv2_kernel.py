"""make_abv2_kernel.py : kernels/abv2_v9v10/ 생성 (kanban t_a91556d8, 파일만 만든다 — push·GPU 금지).

v9_budgetfit.zip / v10_temp10.zip 을 바이트 그대로 읽어 노트북에 내장한다(수정 없음). 노트북은 실행 시 같은 결정적 zip 을 다시 만들어
sha256 을 기대값과 대조하고, 하나라도 다르면 GPU 단계(서버 기동) 전에 중단한다.
서빙·평가 경로는 make_traj12_kernel.py 를 재사용(wheelhouse 설치, VllmServer(어댑터 없음), EvalConfig+Evaluator subprocess, README §7.2 컨텍스트).
입력 경로 탐색과 S0 진단 트리는 src/lora_p1/inputs.py 를 그대로 내장한다. 결정적: 같은 입력이면 출력 바이트가 같다.
"""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPECTED = {
    "v9_budgetfit": "eb3d5ebf21ce39b186d42937de593e3be62bc329024d59e8693e6c5ce1b20c63",
    "v10_temp10": "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08",
}
TASKS = (ROOT / "data" / "valset" / "valset_v2.txt").read_text().split()
OUT_DIR = ROOT / "kernels" / "abv2_v9v10"


def bundle_files(name):
    zp = ROOT / "submissions" / f"{name}.zip"
    zb = zp.read_bytes()
    got = hashlib.sha256(zb).hexdigest()
    assert got == EXPECTED[name], f"{name} zip sha256 불일치: {got}"
    with zipfile.ZipFile(zp) as z:
        return {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}


def build():
    assert len(TASKS) == 47 and len(set(TASKS)) == 47, "valset_v2 는 47개 고유 ID 여야 함"
    files = {k: bundle_files(k) for k in EXPECTED}
    inputs_src = (ROOT / "src" / "lora_p1" / "inputs.py").read_text(encoding="utf-8")
    lib_src = (ROOT / "src" / "abv2" / "abv2_lib.py").read_text(encoding="utf-8")
    tpl = (ROOT / "src" / "abv2" / "abv2_template.py").read_text(encoding="utf-8")
    src = (tpl.replace("__EXPECTED__", repr(EXPECTED)).replace("__TASKS__", repr(TASKS)).replace("__FILES__", repr(files))
           .replace("__SRC_INPUTS__", repr(inputs_src)).replace("__SRC_LIB__", repr(lib_src)))
    meta = {
        "id": "weense/gemma4-abv2-v9v10",
        "title": "gemma4-abv2-v9v10",
        "code_file": "abv2_v9v10.py",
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
    return src, meta


def main(out_dir=OUT_DIR):
    src, meta = build()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "abv2_v9v10.py").write_text(src, encoding="utf-8")
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("wrote", out_dir, len(src), "bytes", "py sha256", hashlib.sha256(src.encode()).hexdigest())


if __name__ == "__main__":
    import sys
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT_DIR)
