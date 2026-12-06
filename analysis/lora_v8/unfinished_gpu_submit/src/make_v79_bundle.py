"""make_v79_bundle.py : submissions/v79_lora_v8/ 번들 폴더 생성 (카드 t_3ade79a2, 제출 0). make_v78_bundle.py 와 같은 방식이다(그 파일은 고치지 않는다).

기준 v10_temp10 폴더를 그대로 복사하고 agent.yaml 의 `model:` 줄 바로 아래에 `adapter: main_lora` 한 줄을 넣는다(= 텍스트 부분). 어댑터는 학습이 끝나야 있으므로 두 단계다.
  1) 텍스트 부분만(지금):   python3 -B src/make_v79_bundle.py                        -> submissions/v79_lora_v8/ (adapters/ 없음)
  2) 어댑터 붙이기(학습 뒤): python3 -B src/make_v79_bundle.py --adapter-dir <ckpt_final 폴더> --adapter-sha <safetensors sha256> --config-sha <adapter_config.json sha256>
     어댑터 두 파일은 인자로 받은 sha256 과 대조한 뒤에만 복사한다(다르면 아무것도 복사하지 않고 종료 코드 1). 자리표시자·형식 틀린 sha 는 종료 코드 2.
     폴더가 없으면 텍스트 부분부터 만든다. 폴더에 이미 adapters/ 가 있으면 중단한다(기존 번들 수정 금지). 텍스트 부분이 기대와 바이트 단위로 다르면 중단한다.
--dst 로 다른 위치에 만들 수 있다(DRYRUN: v7 어댑터를 대역으로 쓴다). zip 은 src/build_zip.py 로 따로 만든다(학습 뒤).
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "submissions" / "v10_temp10"
DST = ROOT / "submissions" / "v79_lora_v8"
ADAPTER_NAME = "main_lora"
MODEL_LINE = "model: gemma-4-31b-it-qat-w4a16-ct\n"
FILES = ("adapter_model.safetensors", "adapter_config.json")
PLACEHOLDER = "PLACEHOLDER_ADAPTER_SHA_UNKNOWN_UNTIL_TRAINING_IS_DONE"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def valid_sha(x) -> bool:
    return isinstance(x, str) and len(x) == 64 and all(c in "0123456789abcdef" for c in x)


def expected_text() -> dict:
    """relative path -> bytes of the text part of the bundle (v10_temp10 + the adapter line)."""
    out = {}
    for p in sorted(SRC.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            out[str(p.relative_to(SRC))] = p.read_bytes()
    ay = out["agent.yaml"].decode("utf-8")
    assert ay.count(MODEL_LINE) == 1, "v10 agent.yaml must have exactly one model line"
    out["agent.yaml"] = ay.replace(MODEL_LINE, MODEL_LINE + f"adapter: {ADAPTER_NAME}\n", 1).encode("utf-8")
    return out


def write_text_part(dst: Path) -> None:
    for rel, data in expected_text().items():
        t = dst / rel
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(data)


def text_part_matches(dst: Path) -> bool:
    want = expected_text()
    have = {str(p.relative_to(dst)): p.read_bytes() for p in sorted(dst.rglob("*")) if p.is_file() and p.relative_to(dst).parts[0] != "adapters" and "__pycache__" not in p.parts}
    return have == want


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dst", type=Path, default=DST)
    ap.add_argument("--adapter-dir", type=Path, default=None, help="folder holding adapter_model.safetensors and adapter_config.json (the TPU kernel's ckpt_final)")
    ap.add_argument("--adapter-sha", default=PLACEHOLDER, help="expected sha256 of adapter_model.safetensors (known after training)")
    ap.add_argument("--config-sha", default=PLACEHOLDER, help="expected sha256 of adapter_config.json")
    a = ap.parse_args(argv)
    dst = a.dst
    if a.adapter_dir is not None:
        if not (valid_sha(a.adapter_sha) and valid_sha(a.config_sha)):
            print("ABORT: --adapter-sha and --config-sha must be 64 lowercase hex sha256 values (the defaults are placeholders); nothing written")
            return 2
        want = {"adapter_model.safetensors": a.adapter_sha, "adapter_config.json": a.config_sha}
        for f, w in want.items():          # check BEFORE anything is written
            s = a.adapter_dir / f
            if not s.is_file() or sha(s) != w:
                print(f"ABORT: {s}: sha256 {sha(s) if s.is_file() else 'missing'} != expected {w}; nothing written")
                return 1
    if dst.exists():
        if a.adapter_dir is None:
            print(f"ABORT: {dst} already exists (existing bundles are never modified)")
            return 1
        if (dst / "adapters").exists():
            print(f"ABORT: {dst}/adapters already exists (never modified)")
            return 1
        if not text_part_matches(dst):
            print(f"ABORT: the text part of {dst} differs from v10_temp10 + the adapter line")
            return 1
    else:
        write_text_part(dst)
        print("wrote text part", dst)
    if a.adapter_dir is not None:
        ad = dst / "adapters" / ADAPTER_NAME
        ad.mkdir(parents=True)
        for f, w in want.items():
            shutil.copy2(a.adapter_dir / f, ad / f)
            assert sha(ad / f) == w, f
    for p in sorted(dst.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(dst)}  {p.stat().st_size:,} B  sha256 {sha(p)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
