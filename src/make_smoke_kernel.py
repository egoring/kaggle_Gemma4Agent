"""make_smoke_kernel.py : kernels/smoke_v16_navskill/ 생성 (kanban t_f3235437 — 파일만 만든다. Kaggle push·GPU 금지).

v16_navskill.zip 을 바이트 그대로 읽어 노트북에 내장한다(수정 없음). 노트북은 실행 시 같은 결정적 zip 을 다시 만들어 sha256 을 대조하고,
다르면 서버 기동 전에 중단한다. 서빙·평가 경로는 abv2_template.py 를 따른다(src/smoke/smoke_template.py).
과제: valset_v4 에서 random.Random(0) 으로 rich 3 + fastapi 2 (각 저장소 ID 를 정렬한 뒤 sample). 결정적: 같은 입력이면 출력 바이트가 같다.
"""
import hashlib
import json
import random
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# 사용법: python3 src/make_smoke_kernel.py [<bundle> <expected_zip_sha256> [out_dir]]
#   인수 없음 = v16_navskill (t_f3235437 에서 만든 커널과 바이트 동일해야 한다).
V16_SHA = "63728405b19161bdcd0fbd19b7ea89d0b6ffb04f34fa0da9112b7f4a3b23270c"
BUNDLE, EXPECTED = ("v16_navskill", V16_SHA)
SEED = 0
N_PER_REPO = (("rich", 3), ("fastapi", 2))
OUT_DIR = ROOT / "kernels" / "smoke_v16_navskill"


def pick_tasks():
    v4 = (ROOT / "data" / "valset" / "valset_v4.txt").read_text().split()
    assert len(v4) == len(set(v4)), "valset_v4 중복"
    rng = random.Random(SEED)
    out = []
    for repo, n in N_PER_REPO:
        pool = sorted(i for i in v4 if i.startswith(repo + "_"))
        assert len(pool) >= n, (repo, len(pool))
        out += rng.sample(pool, n)
    return out


def bundle_files():
    zp = ROOT / "submissions" / f"{BUNDLE}.zip"
    zb = zp.read_bytes()
    got = hashlib.sha256(zb).hexdigest()
    assert got == EXPECTED, f"{BUNDLE} zip sha256 불일치: {got}"
    with zipfile.ZipFile(zp) as z:
        return {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}


def build():
    tasks = pick_tasks()
    assert len(tasks) == 5 and len(set(tasks)) == 5
    # V4 과제가 V2(검증 세트)와 겹치는지는 스모크 목적상 무관하지만(학습 사용 없음) 기록용으로 남긴다.
    files = bundle_files()
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")
    nb = "smoke_" + BUNDLE
    tpl = rd("src/smoke/smoke_template.py")
    src = (tpl.replace("__BUNDLE__", json.dumps(BUNDLE)).replace("__NOTEBOOK__", json.dumps(nb))
           .replace("__EXPECTED__", repr(EXPECTED)).replace("__TASKS__", repr(tasks)).replace("__FILES__", repr(files))
           .replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))).replace("__SRC_LIB__", repr(rd("src/abv2/abv2_lib.py")))
           .replace("__SRC_SUMMARY__", repr(rd("analysis/smoke_summary.py"))))
    if BUNDLE != "v16_navskill":  # 헤더 주석만 번들에 맞게 바꾼다(v16 출력은 불변). 코드 경로는 같다.
        src = src.replace("# smoke_v16_navskill : v16_navskill 실모델 스모크", f"# {nb} : {BUNDLE} 실모델 스모크", 1)
        src = src.replace("사용자 결정(override) 2026-10-29: 제출 대기열 22~30h 사정으로 v16 실모델 스모크(L4x4, 쿼터 약 2~2.5h) 승인(\"둘 다 진행해줘\").",
                          f"{BUNDLE} 실모델 스모크는 사용자 승인 후에만 실행한다(AGENTS.md §2 GPU 사용 원칙).", 1)
        src = src.replace("번들은 v16 zip 하나뿐이고", f"번들은 {BUNDLE} zip 하나뿐이고", 1)
    meta = {
        "id": "weense/gemma4-smoke-" + BUNDLE.replace("_", "-"),
        "title": "gemma4-smoke-" + BUNDLE.replace("_", "-"),
        "code_file": nb + ".py",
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
    return src, meta, tasks


def main(out_dir=OUT_DIR):
    src, meta, tasks = build()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / ("smoke_" + BUNDLE + ".py")).write_text(src, encoding="utf-8")
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("tasks:", tasks)
    print("wrote", out_dir, len(src), "bytes", "py sha256", hashlib.sha256(src.encode()).hexdigest())


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 3:
        BUNDLE, EXPECTED = sys.argv[1], sys.argv[2]
        OUT_DIR = ROOT / "kernels" / ("smoke_" + BUNDLE)
    main(Path(sys.argv[3]) if len(sys.argv) > 3 else OUT_DIR)
