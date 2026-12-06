"""make_lora_v4_verify_kernel.py : LoRA v4 adapter verification kernel (kanban t_cce6e649). Writes files only — Kaggle push / GPU / submission are NOT done here.

Template : src/lora_v4/verify_template.py   (embedded: src/lora_v4/offline_eval.py, src/lora_v4/verify_summary.py, src/abv2/abv2_lib.py, src/lora_p1/inputs.py)
Inputs   : data/lora_v4_build/eval_prompts.jsonl (50 first states + 30 v10-trace mid states; built by src/lora_v4/mid_prompts.py (initial 50 from v3, mid 30 fixed)),
           data/lora_v3/v10_request.json (tools + v10 sampling), submissions/v10_temp10.zip (sha256 pinned below)
Adapter  : never embedded. kernel_sources = the TPU kernel; the kernel looks for <slug>/**/ckpt_final/adapter_model.safetensors and checks its sha256.
           Build the pinned kernel after the TPU run:  python3 src/make_lora_v4_verify_kernel.py --adapter-sha256 <sha256 of adapter_model.safetensors>
           (without --adapter-sha256 you must pass --unpinned; an unpinned kernel aborts at stage B outside DRYRUN).
Output   : kernels/lora_v4_verify/{lora_v4_verify.py, kernel-metadata.json}  (private, internet off, GPU L4 x4)
Deterministic: same inputs -> same bytes.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = "lora_v4_verify"
KERNEL_ID = "weense/gemma4-lora-v4-verify"
DEFAULT_TPU_KERNEL_ID = "weense/gemma4-lora-v4-tpu-train"
OUT_DIR = ROOT / "kernels" / "lora_v4_verify"
V10 = ("v10_temp10", "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08")
TASK_IDS = ["rich_3905", "rich_3006", "rich_3718", "rich_3063", "rich_3934", "rich_3454"]
ADAPTER_NAME = "lora_v4"
ADAPTER_SUBDIR = "ckpt_final"
# Stage caps in minutes (upper bound of the whole kernel = sum <= 240). Harness: 6 tasks x TASK_WALL_CAP_MIN would be 78; each arm gets its own cap.
LIMITS_MIN = {"setup": 10, "server_plain": 18, "harness_base": 78, "server_lora": 18, "offline": 25, "harness_lora": 78, "final": 3}
TASK_WALL_CAP_MIN = 13
N_EVAL_INITIAL, N_EVAL_MID = 50, 30
STAGE_NAMES = list(LIMITS_MIN)


def det_gzip(b: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as g:
        g.write(b)
    return buf.getvalue()


def bundle_files() -> dict:
    name, sha = V10
    zp = ROOT / "submissions" / f"{name}.zip"
    got = hashlib.sha256(zp.read_bytes()).hexdigest()
    assert got == sha, f"{name} zip sha256 mismatch: {got}"
    with zipfile.ZipFile(zp) as z:
        files = {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}
    assert not any(n.startswith("adapters/") for n in files), "v10 bundle must have no adapters"
    assert "model: gemma-4-31b-it-qat-w4a16-ct\n" in files["agent.yaml"]
    return files


def build(adapter_sha: str | None, tpu_kernel_id: str = DEFAULT_TPU_KERNEL_ID):
    assert sum(LIMITS_MIN.values()) <= 240, LIMITS_MIN
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
    tpl = rd("src/lora_v4/verify_template.py")
    eval_bytes = (ROOT / "data/lora_v4_build/eval_prompts.jsonl").read_bytes()
    recs = [json.loads(l) for l in eval_bytes.decode("utf-8").splitlines() if l.strip()]
    n_init, n_mid = sum(r["kind"] == "initial" for r in recs), sum(r["kind"] == "mid" for r in recs)
    assert (n_init, n_mid) == (N_EVAL_INITIAL, N_EVAL_MID), (n_init, n_mid)
    eval_sha = hashlib.sha256(eval_bytes).hexdigest()
    req = json.loads((ROOT / "data/lora_v3/v10_request.json").read_text(encoding="utf-8"))
    tools = req["tools"]
    assert [t["function"]["name"] for t in tools] == ["run_command", "read_file", "edit_file", "write_file", "get_status", "submit_patch", "get_code_neighbors",
                                                       "search_similar_code", "get_code_subgraph"]
    sampling = {k: v for k, v in req.items() if k not in ("messages", "tools")}
    assert (sampling["temperature"], sampling["top_p"], sampling["thinking_token_budget"]) == (1.0, 0.95, 4096), sampling
    v10_request = json.dumps({"tools": tools, "sampling": sampling}, ensure_ascii=False, sort_keys=True)
    files = bundle_files()
    tid_ok = set((ROOT / "data/valset/valset_v4.txt").read_text().split())
    assert all(t in tid_ok for t in TASK_IDS), "harness tasks must be V4 tasks"
    # deterministic zip of the files -> sha must equal the pinned bundle sha (same rule as compare2)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in sorted(files.items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    bundle_sha = hashlib.sha256(buf.getvalue()).hexdigest()
    assert bundle_sha == V10[1], f"rebuilt v10 zip sha {bundle_sha} != {V10[1]}"
    slug = tpu_kernel_id.split("/")[-1]
    src = (tpl.replace("__NOTEBOOK__", json.dumps(NOTEBOOK)).replace("__LIMITS_MIN__", repr(LIMITS_MIN)).replace("__TASK_WALL_CAP_MIN__", str(TASK_WALL_CAP_MIN))
           .replace("__EVAL_GZ_B64__", repr(base64.b64encode(det_gzip(eval_bytes)).decode())).replace("__EVAL_SHA__", repr(eval_sha))
           .replace("__V10_REQUEST__", repr(v10_request)).replace("__BUNDLE_FILES__", repr(files)).replace("__BUNDLE_SHA__", repr(bundle_sha))
           .replace("__TASK_IDS__", repr(TASK_IDS)).replace("__ADAPTER_NAME__", repr(ADAPTER_NAME)).replace("__ADAPTER_SUBDIR__", repr(ADAPTER_SUBDIR))
           .replace("__TPU_KERNEL_SLUG__", repr(slug)).replace("__ADAPTER_SHA__", repr(adapter_sha)).replace("__STAGE_NAMES__", repr(STAGE_NAMES))
           .replace("__SRC_OE__", repr(rd("src/lora_v4/offline_eval.py"))).replace("__SRC_VS__", repr(rd("src/lora_v4/verify_summary.py")))
           .replace("__SRC_ABV2__", repr(rd("src/abv2/abv2_lib.py"))).replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))))
    import re
    left = re.findall(r"__[A-Z0-9_]+__", src)
    left = [x for x in left if x not in ("__name__", "__init__", "__file__", "__future__", "__main__")]
    assert not left, f"unreplaced placeholders: {sorted(set(left))[:10]}"
    meta = {
        "id": KERNEL_ID, "title": "gemma4-lora-v4-verify", "code_file": NOTEBOOK + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"],
        "kernel_sources": [tpu_kernel_id], "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, {"eval_sha": eval_sha, "bundle_sha": bundle_sha, "n_eval": [n_init, n_mid], "limits_sum_min": sum(LIMITS_MIN.values())}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--adapter-sha256", help="sha256 of the TPU kernel's adapter_model.safetensors (pins the kernel)")
    ap.add_argument("--unpinned", action="store_true", help="build without a pinned adapter sha (the kernel then aborts at stage B outside DRYRUN)")
    ap.add_argument("--tpu-kernel-id", default=DEFAULT_TPU_KERNEL_ID)
    a = ap.parse_args(argv)
    if not a.adapter_sha256 and not a.unpinned:
        ap.error("pass --adapter-sha256 <sha> (pinned build) or --unpinned")
    if a.adapter_sha256 and not re.fullmatch(r"[0-9a-f]{64}", a.adapter_sha256):
        ap.error("--adapter-sha256 must be 64 lowercase hex chars")
    src, meta, info = build(a.adapter_sha256, a.tpu_kernel_id)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / (NOTEBOOK + ".py")).write_text(src, encoding="utf-8")
    (a.out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("wrote", a.out_dir, len(src.encode()), "bytes; py sha256", hashlib.sha256(src.encode()).hexdigest(), info, "pinned" if a.adapter_sha256 else "UNPINNED")
    return 0


import re  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
