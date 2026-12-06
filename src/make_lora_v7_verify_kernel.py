"""make_lora_v7_verify_kernel.py : LoRA v7 adapter verification kernel (kanban t_d166296b). Writes files only — Kaggle push / GPU / submission are NOT done here.

Template : src/lora_v7/verify_template.py   (copy of src/lora_v6/verify_template.py (commit 3f2b71a): names, the pinned adapter, stage order (adapter server first) and gate P0 differ; embedded: src/lora_v4/offline_eval.py, src/lora_v7/verify_summary.py (P0 + TIME report-only),
           src/lora_v4/verify_summary.py (as verify_summary_v4), src/abv2/abv2_lib.py, src/lora_p1/inputs.py)
Inputs   : data/lora_v4_build/eval_prompts.jsonl (50 first states + 30 v10-trace mid states; same file as the v4/v5/v6 check, sha pinned below), data/lora_v3/v10_request.json (tools + v10 sampling),
           submissions/v10_temp10.zip (sha256 pinned below)
Adapter  : never embedded. kernel_sources = the v7 TPU kernel; the kernel looks for <slug>/**/ckpt_final/adapter_model.safetensors and checks its sha256 against PINNED_ADAPTER_SHA below
           (the sha fixed by parent card t_d3916b4f / reviewer comment 2026-11-25 20:20 KST; there is NO unpinned build — a kernel whose sha does not match aborts at stage B).
Tasks    : 12 harness tasks (7 always-solved first, then 5 sometimes-solved), two arms (v10, v10 + adapter), sequential; P0 (50 first prompts, both arms) is MEASURED AND REPORTED ONLY (card t_cc8766a1 override): it never stops the run and is not a gate.
Output   : kernels/lora_v7_verify/{lora_v7_verify.py, kernel-metadata.json}  (private, internet off, GPU L4 x4)
Deterministic: same inputs -> same bytes.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = "lora_v7_verify"
KERNEL_ID = "weense/gemma4-lora-v7-verify"
DEFAULT_TPU_KERNEL_ID = "weense/gemma4-lora-v7-tpu-train"
OUT_DIR = ROOT / "kernels" / "lora_v7_verify"
V10 = ("v10_temp10", "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08")
EVAL_SHA = "2f6285ad4197cd77dacbdfe2ea711c3286c4336681da222454ba00c2d6bd03d9"                      # same eval prompt file as the v4 check
# adapter_model.safetensors of outputs/lora_v7/ckpt_final (parent card t_d3916b4f, reviewer comment 2026-11-25 20:20 KST: 2e44cfe0…c478, 108,980,640 B); adapter_config.json sha256 9c569980…f837 (same as v4/v5/v6) is recorded in the kernel's B_adapter stage
# v7 rule (design.md "체크포인트"): final if its native val loss <= 0.2398 (it is 0.202779), so ckpt_final is the adapter under test.
PINNED_ADAPTER_SHA = "2e44cfe0eb8930f774e7e0310a1b16603306f6fb78a77b8670c0f4e2d3dcc478"
ADAPTER_CONFIG_SHA = "9c5699801e8181217c4320799915d976b0a0947a3fa4ee5c17adf3d9a56cf837"
ALWAYS_IDS = ["fastapi_14463", "rich_3006", "rich_3454", "rich_3718", "rich_3882", "rich_3905", "rich_4077"]
SOMETIMES_IDS = ["rich_3063", "rich_3480", "rich_3521", "rich_3772", "rich_3777"]
TASK_IDS = ALWAYS_IDS + SOMETIMES_IDS
ADAPTER_NAME = "lora_v7"
ADAPTER_SUBDIR = "ckpt_final"
# Stage caps in minutes (upper bound of the whole kernel = sum <= 240 -> quota <= 8 h at the L4x4 2x rate). v4 measured: server starts 6.5 / 4.5 min, offline 80 prompts 10 min, 6 tasks 23-27 min per arm.
LIMITS_MIN = {"setup": 6, "server_plain": 15, "harness_base": 85, "server_lora": 15, "offline": 30, "harness_lora": 85, "final": 3}
TASK_WALL_CAP_MIN = 13
N_EVAL_INITIAL, N_EVAL_MID = 50, 30
STAGE_NAMES = list(LIMITS_MIN)
# report-only copies of the 50 initial prompts with the budget wording 40 instead of 28 (card item 10). b40a = every budget phrase (system 2x + user 1x); b40u = only the user's allowance line, as in the v5 training data.
BUDGET_VARIANTS = [
    {"name": "b40a", "replacements": [["system", "## Budget: 28 tool calls, 8 minutes", "## Budget: 40 tool calls, 8 minutes", 1],
                                      ["system", "You have at most 28 tool calls and 8 minutes", "You have at most 40 tool calls and 8 minutes", 1],
                                      ["user", "- Tool calls allowance: 28 calls", "- Tool calls allowance: 40 calls", 1]]},
    {"name": "b40u", "replacements": [["user", "- Tool calls allowance: 28 calls", "- Tool calls allowance: 40 calls", 1]]},
]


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


def check_variants(recs: list) -> dict:
    """Every initial prompt must contain each budget phrase exactly `count` times (so the 40 copies change the budget wording and nothing else)."""
    out = {}
    init = [r for r in recs if r["kind"] == "initial"]
    for v in BUDGET_VARIANTS:
        for role, old, new, count in v["replacements"]:
            n = [sum(m["content"].count(old) for m in r["prompt_messages"] if m["role"] == role and isinstance(m.get("content"), str)) for r in init]
            assert all(x == count for x in n), f"variant {v['name']}: phrase {old!r} ({role}) counts {sorted(set(n))} != {count}"
            assert "40" not in old and "28" in old and "40" in new and "28" not in new
        out[v["name"]] = len(v["replacements"])
    return out


def build(adapter_sha: str, tpu_kernel_id: str = DEFAULT_TPU_KERNEL_ID):
    assert sum(LIMITS_MIN.values()) <= 240, LIMITS_MIN
    assert len(TASK_IDS) == 12 and len(set(TASK_IDS)) == 12 and len(ALWAYS_IDS) == 7
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
    tpl = rd("src/lora_v7/verify_template.py")
    eval_bytes = (ROOT / "data/lora_v4_build/eval_prompts.jsonl").read_bytes()
    eval_sha = hashlib.sha256(eval_bytes).hexdigest()
    assert eval_sha == EVAL_SHA, f"eval prompts sha {eval_sha} != {EVAL_SHA}"
    recs = [json.loads(l) for l in eval_bytes.decode("utf-8").splitlines() if l.strip()]
    n_init, n_mid = sum(r["kind"] == "initial" for r in recs), sum(r["kind"] == "mid" for r in recs)
    assert (n_init, n_mid) == (N_EVAL_INITIAL, N_EVAL_MID), (n_init, n_mid)
    variants_checked = check_variants(recs)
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
           .replace("__TASK_IDS__", repr(TASK_IDS)).replace("__ALWAYS_IDS__", repr(ALWAYS_IDS)).replace("__ADAPTER_NAME__", repr(ADAPTER_NAME)).replace("__ADAPTER_SUBDIR__", repr(ADAPTER_SUBDIR))
           .replace("__TPU_KERNEL_SLUG__", repr(slug)).replace("__ADAPTER_SHA__", repr(adapter_sha)).replace("__STAGE_NAMES__", repr(STAGE_NAMES))
           .replace("__BUDGET_VARIANTS__", repr(BUDGET_VARIANTS))
           .replace("__SRC_OE__", repr(rd("src/lora_v4/offline_eval.py"))).replace("__SRC_VS4__", repr(rd("src/lora_v4/verify_summary.py"))).replace("__SRC_VS__", repr(rd("src/lora_v7/verify_summary.py")))
           .replace("__SRC_ABV2__", repr(rd("src/abv2/abv2_lib.py"))).replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))))
    left = re.findall(r"__[A-Z0-9_]+__", src)
    left = [x for x in left if x not in ("__name__", "__init__", "__file__", "__future__", "__main__")]
    assert not left, f"unreplaced placeholders: {sorted(set(left))[:10]}"
    meta = {
        "id": KERNEL_ID, "title": "gemma4-lora-v7-verify", "code_file": NOTEBOOK + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"],
        "kernel_sources": [tpu_kernel_id], "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, {"eval_sha": eval_sha, "bundle_sha": bundle_sha, "n_eval": [n_init, n_mid], "limits_sum_min": sum(LIMITS_MIN.values()), "tasks": len(TASK_IDS), "variants": variants_checked}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--adapter-sha256", default=PINNED_ADAPTER_SHA, help="sha256 of the TPU kernel's adapter_model.safetensors (default = the pinned v7 value (ckpt_final); there is no unpinned build)")
    ap.add_argument("--tpu-kernel-id", default=DEFAULT_TPU_KERNEL_ID)
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[0-9a-f]{64}", a.adapter_sha256):
        ap.error("--adapter-sha256 must be 64 lowercase hex chars")
    src, meta, info = build(a.adapter_sha256, a.tpu_kernel_id)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / (NOTEBOOK + ".py")).write_text(src, encoding="utf-8")
    (a.out_dir / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("wrote", a.out_dir, len(src.encode()), "bytes; py sha256", hashlib.sha256(src.encode()).hexdigest(), "meta sha256", hashlib.sha256((a.out_dir / "kernel-metadata.json").read_bytes()).hexdigest(), info,
          "pinned", a.adapter_sha256[:8])
    return 0


if __name__ == "__main__":
    sys.exit(main())
