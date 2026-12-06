"""make_v78_bundle.py : submissions/v78_lora_v7/ 번들 폴더 생성 (카드 t_364ba353, 제출 0).

기준 v10_temp10 폴더를 그대로 복사하고, (1) agent.yaml 의 `model:` 줄 바로 아래에 `adapter: main_lora` 한 줄을 넣고,
(2) adapters/main_lora/ 에 LoRA v7 ckpt_final 의 두 파일을 넣는다(부모 카드 t_d3916b4f 이 고정한 sha256 과 대조, 다르면 중단).
번들 폴더가 이미 있으면 중단한다(기존 번들 수정 금지). zip 은 src/build_zip.py 로 따로 만든다.
삽입 위치·방식은 LoRA v5/v6 GPU 점검 어댑터 팔(src/lora_v5/verify_template.py 337행)과 v21_loradummy 와 같다.
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "submissions" / "v10_temp10"
DST = ROOT / "submissions" / "v78_lora_v7"
CKPT = ROOT / "outputs" / "lora_v7" / "ckpt_final"
ADAPTER_NAME = "main_lora"
PIN = {  # 부모 t_d3916b4f 리뷰 코멘트에 고정된 값 (ckpt_final)
    "adapter_model.safetensors": "2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478",
    "adapter_config.json": "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837",
}
MODEL_LINE = "model: gemma-4-31b-it-qat-w4a16-ct\n"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    if DST.exists():
        print(f"ABORT: {DST} already exists (existing bundles are never modified)")
        return 1
    for p in sorted(SRC.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            t = DST / p.relative_to(SRC)
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, t)
    ay = (DST / "agent.yaml").read_text(encoding="utf-8")
    assert ay.count(MODEL_LINE) == 1, "v10 agent.yaml must have exactly one model line"
    (DST / "agent.yaml").write_text(ay.replace(MODEL_LINE, MODEL_LINE + f"adapter: {ADAPTER_NAME}\n", 1), encoding="utf-8")
    ad = DST / "adapters" / ADAPTER_NAME
    ad.mkdir(parents=True)
    for f, want in PIN.items():
        s = CKPT / f
        got = sha(s)
        assert got == want, f"{s}: sha256 {got} != pinned {want}"
        shutil.copy2(s, ad / f)
        assert sha(ad / f) == want, f
    print("wrote", DST)
    for p in sorted(DST.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(DST)}  {p.stat().st_size:,} B  sha256 {sha(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
