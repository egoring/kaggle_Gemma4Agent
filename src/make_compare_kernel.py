"""make_compare_kernel.py : kernels/compare_editpath/ 생성 (kanban t_c2e16052 — 파일만 만든다. Kaggle push·GPU 금지).

번들 3개(v10_temp10, v14_editfallback, v18_cmdedit)의 zip 을 바이트 그대로 읽어 노트북에 내장한다(수정 없음). 노트북은 실행 시 같은 결정적 zip 을
다시 만들어 sha256 을 대조하고, 하나라도 다르면 서버 기동 전에 ABORT B 한다. 템플릿은 src/compare/compare_template.py
(= src/smoke/smoke_template.py 에서 src/compare/derive_template.py 로 파생). 서빙·평가 경로는 스모크와 같다.
과제 8개: 편집 거부가 많았던 5개(abv2 v9+v10 missing_param 합 상위) + 대조 3개(abv2 에서 v9·v10 모두 푼 V4 과제 7개 중 random.Random(0).sample(sorted, 3)). 결정적.
"""
import hashlib
import json
import random
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLES = [   # 정규 순서. 과제 k 마다 k%3 만큼 왼쪽 회전해서 돌린다.
    ("v10_temp10", "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08"),
    ("v14_editfallback", "ffde3aeeef9e3f737a0dd62e3498686882b72d1fb3bbd3e26fc8de28a8dd0cbe"),
    ("v18_cmdedit", "f8edb6fd305bba7fa7ae78731caba753d1500b7a14632cf75d5e680e49659360"),
]
CORE_TASKS = ["rich_3063", "rich_3934", "rich_3454", "rich_3882", "rich_4077"]
CONTROL_POOL = ["fastapi_14372", "rich_2725", "rich_2943", "rich_3006", "rich_3278", "rich_3718", "rich_3905"]   # abv2 에서 v9·v10 둘 다 해결한 V4 과제 7개
TASK_ORDER = ['rich_3063', 'rich_3905', 'rich_3934', 'rich_3006', 'rich_3454', 'rich_3718', 'rich_3882', 'rich_4077']   # 실행 순서(대조 3개는 2·4·6번째)
OUT_DIR = ROOT / "kernels" / "compare_editpath"
NOTEBOOK = "compare_editpath"


def pick_tasks():
    v4 = set((ROOT / "data" / "valset" / "valset_v4.txt").read_text().split())
    controls = random.Random(0).sample(sorted(CONTROL_POOL), 3)
    tasks = CORE_TASKS + controls
    assert len(tasks) == 8 and len(set(tasks)) == 8
    assert all(t in v4 for t in tasks), [t for t in tasks if t not in v4]
    assert set(controls) == {"rich_3905", "rich_3006", "rich_3718"}, controls   # 카드에 사전 등록된 대조 3개
    tasks = TASK_ORDER   # t_cef7039b 0번 (a): 대조 과제가 사이사이 들어가도록 고정 순서(번들 회전 k%3 은 그대로)
    assert sorted(tasks) == sorted(CORE_TASKS + controls)
    return tasks


def bundle_files():
    out = {}
    for name, sha in BUNDLES:
        zp = ROOT / "submissions" / f"{name}.zip"
        got = hashlib.sha256(zp.read_bytes()).hexdigest()
        assert got == sha, f"{name} zip sha256 불일치: {got}"
        with zipfile.ZipFile(zp) as z:
            out[name] = {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}
    return out


def build():
    tasks = pick_tasks()
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")
    src = (rd("src/compare/compare_template.py").replace("__NOTEBOOK__", json.dumps(NOTEBOOK)).replace("__BUNDLES__", repr(BUNDLES))
           .replace("__TASKS__", repr(tasks)).replace("__FILES__", repr(bundle_files()))
           .replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))).replace("__SRC_LIB__", repr(rd("src/abv2/abv2_lib.py")))
           .replace("__SRC_SUMMARY__", repr(rd("analysis/smoke_summary.py"))).replace("__SRC_MALFORMED__", repr(rd("analysis/malformed_args.py")))
           .replace("__SRC_COMPARE__", repr(rd("analysis/compare_summary.py"))))
    meta = {
        "id": "weense/gemma4-compare-editpath", "title": "gemma4-compare-editpath", "code_file": NOTEBOOK + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"], "kernel_sources": [],
        "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, tasks


def main(out_dir=OUT_DIR):
    src, meta, tasks = build()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / (NOTEBOOK + ".py")).write_text(src, encoding="utf-8")
    (out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("tasks:", tasks)
    print("wrote", out_dir, len(src), "chars", len(src.encode()), "bytes", "py sha256", hashlib.sha256(src.encode()).hexdigest())


if __name__ == "__main__":
    import sys
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT_DIR)
