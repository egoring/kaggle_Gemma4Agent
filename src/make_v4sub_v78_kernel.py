"""make_v4sub_v78_kernel.py : v78 vs v10 paired A/B on V4 tasks — two Kaggle kernels per set (kanban t_e2892d31 first-64 set "sub", design t_2aef2d8f; t_7fff80d2 all-108 set "full"). Writes files only — Kaggle push / GPU / submission are NOT done here.
Sets (--set sub|full|all, default all): sub = v4sub_v78_k1/k2 (2 x 32, harness 185 min/arm, total 410 min); full = v4full_v78_k1/k2 (2 x 54, harness 315 min/arm, total 690 min). See SETS below.

Template : src/v4sub_v78/kernel_template.py   (derived from src/lora_v7/verify_template.py (commit 49ed89e) minus the offline stages P0/G1/G2/budget40 and minus the verdict;
           embedded: src/abv2/abv2_lib.py, src/lora_p1/inputs.py, the v10_temp10 bundle text files)
Tasks    : the first 64 of src/v4full_pick.order() (seed 20261104, all 108 V4 tasks): K1 = order 0..31 (arms base -> v78), K2 = order 32..63 (arms v78 -> base). No overlap.
Arms     : base = submissions/v10_temp10.zip (sha pinned below, text embedded) ; v78 = the SUBMITTED zip submissions/v78_lora_v7.zip (sha pinned below), NOT embedded (86 MB):
           kernel_sources = the v78 submit notebook; the kernel reads its output submission.zip and checks the sha256 before any server starts.
Limits   : TASK_WALL_CAP 13 min, harness 3 h 05 min per arm, TOTAL_LIMIT 6 h 50 min (pre-registered; do not change).
Output   : kernels/v4sub_v78_k1/{v4sub_v78_k1.py, kernel-metadata.json}, kernels/v4sub_v78_k2/{...}   (private, internet off, GPU L4 x4)
Deterministic: same inputs -> same bytes.

Single-arm sets (t_83f4519f, --set v69one|v46one|v12one|one): ONE already-submitted candidate bundle per kernel pair, no v10 arm, no adapter.
           kernels/v4one_<cand>_k1 (order 0..53) and kernels/v4one_<cand>_k2 (order 54..107); template src/v4one/kernel_template.py; bundle text embedded, zip sha pinned in ONE_SETS.
           The v10 side of each pair is the existing record of the v4full_v78 kernels (results/v4full_v78/v4_grade_base.jsonl); see analysis/v4one/runbook.md.
           `--set all` is unchanged (sub + full only); `--set one` writes the six single-arm kernels.

Same-kernel A/B v12 vs v10 (t_149d4ef8, --set ab12): kernels/v4ab12_k1 (order 0..53, arms base -> v12) and kernels/v4ab12_k2 (order 54..107, arms v12 -> base); template src/v4ab12/kernel_template.py.
           Same tasks / arm crossing / limits as the v4full_v78 kernels (task 13, harness 315 per arm, total 690). Arm "base" = v10_temp10, arm "v12" = v12_noscratch; both bundle texts embedded, zip shas pinned and checked in the kernel; no LoRA anywhere.
"""
import argparse
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from v4full_pick import order as v4full_order  # noqa: E402

V10 = ("v10_temp10", "b217467bc6f89578a4e22e985bdfcca80f4c73ab413839d5397886901c440e08")
V78 = ("v78_lora_v7", "c3e67d7969ba03a38e1aa238d528598a6b517ff367173f7278631c8da8e7a57e")
V78_KERNEL_ID = "weense/gemma4-agent-submit-v78-lora-v7"        # the notebook whose output submission.zip is the submitted v78 zip
ADAPTER_NAME = "main_lora"
TASK_WALL_CAP_MIN = 13
# Two pre-registered kernel sets (do not change the numbers). Both share one template; a set only differs in task count, harness/total limits, names and header text.
#   sub  (t_e2892d31): first 64 of v4full_pick order, 2 x 32 tasks. setup 6 + server 15 + harness 185 + server 15 + harness 185 + final 4 = 410 = 6 h 50 min (sum == total).
#   full (t_7fff80d2): all 108,                        2 x 54 tasks. harness 5 h 15 min = 315 per arm, TOTAL_LIMIT 11 h 30 min = 690 (user override 11/26: Kaggle session limit 12 h).
#                      Other stage caps are unchanged (setup 6, server 15 x 2, final 4), so the stage caps sum to 670 and 20 min of the total are unallocated slack (not tightened, not used).
SETS = {
    "sub": {
        "n": 64, "limits": {"setup": 6, "server_first": 15, "harness_first": 185, "server_second": 15, "harness_second": 185, "final": 4}, "total": 410,
        "prefix": "v4sub_v78", "kid": "gemma4-v4sub-v78", "scope": "the first 64 V4 tasks", "card": "t_e2892d31 (design: t_2aef2d8f)",
    },
    "full": {
        "n": 108, "limits": {"setup": 6, "server_first": 15, "harness_first": 315, "server_second": 15, "harness_second": 315, "final": 4}, "total": 690,
        "prefix": "v4full_v78", "kid": "gemma4-v4full-v78", "scope": "all 108 V4 tasks", "card": "t_7fff80d2 (user override 2026-11-26: Kaggle session limit 12 h)",
    },
}
# backwards-compatible names for the 64-task set (tests / other scripts import these)
N_TASKS = SETS["sub"]["n"]
HALF = N_TASKS // 2
LIMITS_MIN = SETS["sub"]["limits"]
TOTAL_LIMIT_MIN = SETS["sub"]["total"]
TEMPLATE = ROOT / "src" / "v4sub_v78" / "kernel_template.py"


def kernels_of(set_name: str) -> dict:
    """k1 = order 0..half-1 (arms base -> v78), k2 = order half..n-1 (arms v78 -> base)."""
    s = SETS[set_name]
    half = s["n"] // 2
    return {
        "k1": {"notebook": f"{s['prefix']}_k1", "kernel_id": f"weense/{s['kid']}-k1", "lo": 0, "hi": half, "arm_order": ["base", "v78"]},
        "k2": {"notebook": f"{s['prefix']}_k2", "kernel_id": f"weense/{s['kid']}-k2", "lo": half, "hi": s["n"], "arm_order": ["v78", "base"]},
    }


KERNELS = kernels_of("sub")


def task_order(n: int = N_TASKS) -> list:
    o = v4full_order()[:n]
    assert len(o) == n and len(set(o)) == n
    return o


def bundle_files() -> dict:
    name, sha = V10
    zp = ROOT / "submissions" / f"{name}.zip"
    got = hashlib.sha256(zp.read_bytes()).hexdigest()
    assert got == sha, f"{name} zip sha256 mismatch: {got}"
    with zipfile.ZipFile(zp) as z:
        files = {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}
    assert not any(n.startswith("adapters/") for n in files), "v10 bundle must have no adapters"
    assert "model: gemma-4-31b-it-qat-w4a16-ct\n" in files["agent.yaml"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:                     # deterministic zip of the text files must equal the pinned zip sha (same rule as compare2 / verify)
        for n, text in sorted(files.items()):
            zi = zipfile.ZipInfo(n, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    rebuilt = hashlib.sha256(buf.getvalue()).hexdigest()
    assert rebuilt == sha, f"rebuilt v10 zip sha {rebuilt} != {sha}"
    return files


def check_v78_zip() -> str:
    name, sha = V78
    zp = ROOT / "submissions" / f"{name}.zip"
    got = hashlib.sha256(zp.read_bytes()).hexdigest()
    assert got == sha, f"{name} zip sha256 mismatch: {got}"
    with zipfile.ZipFile(zp) as z:
        names = sorted(z.namelist())
        assert f"adapters/{ADAPTER_NAME}/adapter_model.safetensors" in names and f"adapters/{ADAPTER_NAME}/adapter_config.json" in names, names
        assert f"adapter: {ADAPTER_NAME}\n" in z.read("agent.yaml").decode("utf-8")
    return got


def build(key: str, files: dict, order: list, set_name: str = "sub"):
    s = SETS[set_name]
    k = kernels_of(set_name)[key]
    limits, total = s["limits"], s["total"]
    tasks = order[k["lo"]:k["hi"]]
    assert len(tasks) == s["n"] // 2
    tid_ok = set((ROOT / "data/valset/valset_v4.txt").read_text().split())
    assert all(t in tid_ok for t in tasks), "tasks must be V4 tasks"
    if set_name == "sub":
        assert sum(limits.values()) == total == 410
    else:   # full: harness 5h15m per arm, total 11h30m; stage caps sum to 670 (< 690, slack 20 min)
        assert limits["harness_first"] == limits["harness_second"] == 315 == 5 * 60 + 15 and total == 690 == 11 * 60 + 30 and sum(limits.values()) <= total
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
    bundle_sha = V10[1]
    src = (TEMPLATE.read_text(encoding="utf-8")
           .replace("__SCOPE_TEXT__", s["scope"]).replace("__CARD_TEXT__", s["card"])
           .replace("__NOTEBOOK__", json.dumps(k["notebook"])).replace("__LIMITS_MIN__", repr(limits)).replace("__TOTAL_LIMIT_MIN__", str(total))
           .replace("__TASK_WALL_CAP_MIN__", str(TASK_WALL_CAP_MIN)).replace("__BUNDLE_FILES__", repr(files)).replace("__BASE_SHA__", repr(bundle_sha))
           .replace("__V78_SHA__", repr(V78[1])).replace("__V78_SLUG__", repr(V78_KERNEL_ID.split("/")[-1])).replace("__TASK_IDS__", repr(tasks))
           .replace("__ORDER_OFFSET__", str(k["lo"])).replace("__ARM_ORDER_TEXT__", " -> ".join(k["arm_order"])).replace("__ARM_ORDER__", repr(k["arm_order"]))
           .replace("__ADAPTER_NAME__", repr(ADAPTER_NAME)).replace("__N_TASKS__", str(len(tasks))).replace("__ORDER_FIRST__", str(k["lo"])).replace("__ORDER_LAST__", str(k["hi"] - 1))
           .replace("__SRC_ABV2__", repr(rd("src/abv2/abv2_lib.py"))).replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))))
    left = [x for x in re.findall(r"__[A-Z0-9_]+__", src) if x not in ("__name__", "__init__", "__file__", "__future__", "__main__")]
    assert not left, f"unreplaced placeholders: {sorted(set(left))[:10]}"
    meta = {
        "id": k["kernel_id"], "title": k["kernel_id"].split("/")[-1], "code_file": k["notebook"] + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"],
        "kernel_sources": [V78_KERNEL_ID], "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, {"tasks": len(tasks), "order": f"{k['lo']}..{k['hi'] - 1}", "arm_order": k["arm_order"], "limits_sum_min": sum(limits.values()), "total_limit_min": total}


# ---------------------------------------------------------------------------------------------- single-arm sets (t_83f4519f)
# Pre-registered limits (do not change, do not tighten): v46 / v12 (8-minute bundles): task 13 min, harness 315 min, TOTAL 350 min; v69 (10-minute bundle): task 15 min, harness 360 min, TOTAL 400 min.
# Stage caps per kernel: setup 6 + server 15 + harness H + final 4 (one server, one arm) -> 340 (<= 350) / 385 (<= 400); the rest of the total is unallocated slack.
ONE_TEMPLATE = ROOT / "src" / "v4one" / "kernel_template.py"
ONE_N_TASKS = 108
ONE_SETS = {
    "v69one": {"cand": "v69_nog_time10", "sha": "238f83bc7c9c44f4d05937034c714fc75495c54e2f2ac45f0834caf8b8f4af01", "key": "v69", "max_time": 10, "task_cap": 15, "harness": 360, "total": 400},
    "v46one": {"cand": "v46_argguard", "sha": "bc0237f3675090288de0ee01b06c0bdf5bd51e6fad5cef8e2209f350500fb311", "key": "v46", "max_time": 8, "task_cap": 13, "harness": 315, "total": 350},
    "v12one": {"cand": "v12_noscratch", "sha": "f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597", "key": "v12", "max_time": 8, "task_cap": 13, "harness": 315, "total": 350},
}


def one_limits(set_name: str) -> dict:
    return {"setup": 6, "server_first": 15, "harness_first": ONE_SETS[set_name]["harness"], "final": 4}


def one_kernels(set_name: str) -> dict:
    s = ONE_SETS[set_name]
    half = ONE_N_TASKS // 2
    return {k: {"notebook": f"v4one_{s['key']}_{k}", "kernel_id": f"weense/gemma4-v4one-{s['key']}-{k}", "lo": lo, "hi": hi}
            for k, lo, hi in (("k1", 0, half), ("k2", half, ONE_N_TASKS))}


def one_bundle_files(set_name: str) -> dict:
    s = ONE_SETS[set_name]
    zp = ROOT / "submissions" / f"{s['cand']}.zip"
    got = hashlib.sha256(zp.read_bytes()).hexdigest()
    assert got == s["sha"], f"{s['cand']} zip sha256 mismatch: {got}"
    with zipfile.ZipFile(zp) as z:
        files = {n: z.read(n).decode("utf-8") for n in sorted(z.namelist()) if not n.endswith("/")}
    assert not any(n.startswith("adapters/") for n in files), f"{s['cand']} bundle must have no adapters"
    assert "model: gemma-4-31b-it-qat-w4a16-ct\n" in files["agent.yaml"]
    assert re.search(rf"max_time_minutes:\s*{s['max_time']}\s*$", files["eval_config.yaml"], re.M), f"{s['cand']}: eval_config max_time_minutes != {s['max_time']}"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:                     # same deterministic rebuild rule as bundle_files(): the rebuilt zip must equal the pinned zip sha
        for n, text in sorted(files.items()):
            zi = zipfile.ZipInfo(n, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    rebuilt = hashlib.sha256(buf.getvalue()).hexdigest()
    assert rebuilt == s["sha"], f"rebuilt {s['cand']} zip sha {rebuilt} != {s['sha']}"
    return files


def build_one(set_name: str, key: str, files: dict, order: list):
    s, k = ONE_SETS[set_name], one_kernels(set_name)[key]
    limits, total = one_limits(set_name), s["total"]
    tasks = order[k["lo"]:k["hi"]]
    assert len(tasks) == ONE_N_TASKS // 2
    tid_ok = set((ROOT / "data/valset/valset_v4.txt").read_text().split())
    assert all(t in tid_ok for t in tasks), "tasks must be V4 tasks"
    assert sum(limits.values()) <= total and limits["harness_first"] == s["harness"], (limits, total)
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
    src = (ONE_TEMPLATE.read_text(encoding="utf-8")
           .replace("__SCOPE_TEXT__", "all 108 V4 tasks").replace("__CARD_TEXT__", "t_83f4519f (single-arm candidate run; paired with the v10 record of t_4dd14372)")
           .replace("__NOTEBOOK__", json.dumps(k["notebook"])).replace("__LIMITS_MIN__", repr(limits)).replace("__TOTAL_LIMIT_MIN__", str(total))
           .replace("__TASK_WALL_CAP_MIN__", str(s["task_cap"])).replace("__BUNDLE_FILES__", repr(files)).replace("__CAND_NAME_REPR__", repr(s["cand"])).replace("__CAND_NAME__", s["cand"])
           .replace("__CAND_SHA__", repr(s["sha"])).replace("__CAND_MAX_TIME_MIN__", str(s["max_time"])).replace("__ARM__", repr(s["key"])).replace("__TASK_IDS__", repr(tasks))
           .replace("__ORDER_OFFSET__", str(k["lo"])).replace("__N_TASKS__", str(len(tasks))).replace("__ORDER_FIRST__", str(k["lo"])).replace("__ORDER_LAST__", str(k["hi"] - 1))
           .replace("__SRC_ABV2__", repr(rd("src/abv2/abv2_lib.py"))).replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))))
    left = [x for x in re.findall(r"__[A-Z0-9_]+__", src) if x not in ("__name__", "__init__", "__file__", "__future__", "__main__")]
    assert not left, f"unreplaced placeholders: {sorted(set(left))[:10]}"
    meta = {
        "id": k["kernel_id"], "title": k["kernel_id"].split("/")[-1], "code_file": k["notebook"] + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"],
        "kernel_sources": [], "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, {"tasks": len(tasks), "order": f"{k['lo']}..{k['hi'] - 1}", "limits_sum_min": sum(limits.values()), "total_limit_min": total, "task_cap_min": s["task_cap"]}


# ---------------------------------------------------------------------------------------------- same-kernel A/B v12 vs v10 (t_149d4ef8, set "ab12")
# Same as the "full" set (108 tasks, 2 x 54 in src/v4full_pick.py order, arm order crossed: k1 base -> cand, k2 cand -> base, same limits as v4full_v78: task 13 min, harness 315 min per arm, TOTAL 690 min)
# with two differences only: (1) the second arm is the plain bundle submissions/v12_noscratch.zip (sha pinned below, text embedded, checked inside the kernel before any server) instead of the submitted v78 zip;
# (2) no LoRA: no adapter attach check / --enable-lora; instead a negative check per arm (server command without LoRA flags, served ids without adapter). Template: src/v4ab12/kernel_template.py.
AB12_TEMPLATE = ROOT / "src" / "v4ab12" / "kernel_template.py"
AB12 = {"cand": "v12_noscratch", "sha": "f027ff6e84b4f2bf60feee68451bb4bfe841470378a1a52e4823e8cad6221597", "key": "v12", "max_time": 8, "n": SETS["full"]["n"],
        "limits": SETS["full"]["limits"], "total": SETS["full"]["total"], "prefix": "v4ab12", "kid": "gemma4-v4ab12", "scope": "all 108 V4 tasks",
        "card": "t_149d4ef8 (same-kernel A/B v12_noscratch vs v10_temp10; limits identical to the v4full_v78 kernels)"}


def ab12_kernels() -> dict:
    s = AB12
    half = s["n"] // 2
    return {
        "k1": {"notebook": f"{s['prefix']}_k1", "kernel_id": f"weense/{s['kid']}-k1", "lo": 0, "hi": half, "arm_order": ["base", s["key"]]},
        "k2": {"notebook": f"{s['prefix']}_k2", "kernel_id": f"weense/{s['kid']}-k2", "lo": half, "hi": s["n"], "arm_order": [s["key"], "base"]},
    }


def ab12_files() -> tuple:
    """-> (v10 files, v12 files). Both from the committed zips (sha + deterministic rebuild asserted by bundle_files() / one_bundle_files())."""
    assert AB12["sha"] == ONE_SETS["v12one"]["sha"] and AB12["cand"] == ONE_SETS["v12one"]["cand"] and AB12["max_time"] == ONE_SETS["v12one"]["max_time"]
    return bundle_files(), one_bundle_files("v12one")


def build_ab12(key: str, base_files: dict, cand_files: dict, order: list):
    s, k = AB12, ab12_kernels()[key]
    limits, total = s["limits"], s["total"]
    assert limits == SETS["full"]["limits"] and total == SETS["full"]["total"] and TASK_WALL_CAP_MIN == 13      # limits are the v4full_v78 ones (pre-registered, not to be changed)
    assert limits["harness_first"] == limits["harness_second"] == 315 and total == 690 and sum(limits.values()) <= total
    tasks = order[k["lo"]:k["hi"]]
    assert len(tasks) == s["n"] // 2
    tid_ok = set((ROOT / "data/valset/valset_v4.txt").read_text().split())
    assert all(t in tid_ok for t in tasks), "tasks must be V4 tasks"
    rd = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
    src = (AB12_TEMPLATE.read_text(encoding="utf-8")
           .replace("__SCOPE_TEXT__", s["scope"]).replace("__CARD_TEXT__", s["card"]).replace("__CAND_NAME_TEXT__", s["cand"]).replace("__CAND_KEY_TEXT__", s["key"])
           .replace("__NOTEBOOK__", json.dumps(k["notebook"])).replace("__LIMITS_MIN__", repr(limits)).replace("__TOTAL_LIMIT_MIN__", str(total))
           .replace("__TASK_WALL_CAP_MIN__", str(TASK_WALL_CAP_MIN)).replace("__CAND_NAME__", repr(s["cand"])).replace("__CAND_KEY__", repr(s["key"]))
           .replace("__BASE_SHA__", repr(V10[1])).replace("__CAND_SHA__", repr(s["sha"])).replace("__MAX_TIME_MIN__", str(s["max_time"])).replace("__TASK_IDS__", repr(tasks))
           .replace("__ORDER_OFFSET__", str(k["lo"])).replace("__ARM_ORDER_TEXT__", " -> ".join(k["arm_order"])).replace("__ARM_ORDER__", repr(k["arm_order"]))
           .replace("__N_TASKS__", str(len(tasks))).replace("__ORDER_FIRST__", str(k["lo"])).replace("__ORDER_LAST__", str(k["hi"] - 1))
           .replace("__BASE_FILES__", repr(base_files)).replace("__CAND_FILES__", repr(cand_files))
           .replace("__SRC_ABV2__", repr(rd("src/abv2/abv2_lib.py"))).replace("__SRC_INPUTS__", repr(rd("src/lora_p1/inputs.py"))))
    left = [x for x in re.findall(r"__[A-Z0-9_]+__", src) if x not in ("__name__", "__init__", "__file__", "__future__", "__main__")]
    assert not left, f"unreplaced placeholders: {sorted(set(left))[:10]}"
    meta = {
        "id": k["kernel_id"], "title": k["kernel_id"].split("/")[-1], "code_file": k["notebook"] + ".py", "language": "python", "kernel_type": "script",
        "is_private": True, "enable_gpu": True, "enable_tpu": False, "enable_internet": False,
        "dataset_sources": ["metric/gemma-4-developer-agent-wheelhouse"], "competition_sources": ["gemma-4-developer-agent"],
        "kernel_sources": [], "model_sources": ["google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"], "machine_shape": "NvidiaL4",
        "docker_image": "gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461",
    }
    return src, meta, {"tasks": len(tasks), "order": f"{k['lo']}..{k['hi'] - 1}", "arm_order": k["arm_order"], "limits_sum_min": sum(limits.values()), "total_limit_min": total}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-root", type=Path, default=ROOT / "kernels", help="writes <out-root>/<prefix>_k1 and <prefix>_k2 for each selected set")
    ap.add_argument("--set", choices=["sub", "full", "all", "v69one", "v46one", "v12one", "one", "ab12"], default="all", help="sub = first 64 tasks (v4sub_v78_k1/k2), full = all 108 (v4full_v78_k1/k2), all = sub + full (default, unchanged); v69one|v46one|v12one = single-arm candidate kernels v4one_<cand>_k1/k2 (all 108 tasks); one = all three; ab12 = same-kernel A/B v12_noscratch vs v10_temp10, kernels v4ab12_k1/k2 (all 108 tasks, 2 x 54)")
    a = ap.parse_args(argv)
    if a.set == "ab12":
        order = task_order(AB12["n"])
        assert set(order[:AB12["n"] // 2]).isdisjoint(order[AB12["n"] // 2:])
        base_files, cand_files = ab12_files()
        for key, k in ab12_kernels().items():
            src, meta, info = build_ab12(key, base_files, cand_files, order)
            out = a.out_root / k["notebook"]
            out.mkdir(parents=True, exist_ok=True)
            (out / (k["notebook"] + ".py")).write_text(src, encoding="utf-8")
            (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            print("wrote", out, len(src.encode()), "bytes; py sha256", hashlib.sha256(src.encode()).hexdigest(), "meta sha256", hashlib.sha256((out / "kernel-metadata.json").read_bytes()).hexdigest(), info)
        return 0
    if a.set in ONE_SETS or a.set == "one":
        order = task_order(ONE_N_TASKS)
        assert set(order[:ONE_N_TASKS // 2]).isdisjoint(order[ONE_N_TASKS // 2:])
        for set_name in (list(ONE_SETS) if a.set == "one" else [a.set]):
            files = one_bundle_files(set_name)
            for key, k in one_kernels(set_name).items():
                src, meta, info = build_one(set_name, key, files, order)
                out = a.out_root / k["notebook"]
                out.mkdir(parents=True, exist_ok=True)
                (out / (k["notebook"] + ".py")).write_text(src, encoding="utf-8")
                (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
                print("wrote", out, len(src.encode()), "bytes; py sha256", hashlib.sha256(src.encode()).hexdigest(), "meta sha256", hashlib.sha256((out / "kernel-metadata.json").read_bytes()).hexdigest(), info)
        return 0
    files = bundle_files()
    check_v78_zip()
    for set_name in (["sub", "full"] if a.set == "all" else [a.set]):
        n = SETS[set_name]["n"]
        order = task_order(n)
        assert set(order[:n // 2]).isdisjoint(order[n // 2:])
        for key, k in kernels_of(set_name).items():
            src, meta, info = build(key, files, order, set_name)
            out = a.out_root / k["notebook"]
            out.mkdir(parents=True, exist_ok=True)
            (out / (k["notebook"] + ".py")).write_text(src, encoding="utf-8")
            (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            print("wrote", out, len(src.encode()), "bytes; py sha256", hashlib.sha256(src.encode()).hexdigest(), "meta sha256", hashlib.sha256((out / "kernel-metadata.json").read_bytes()).hexdigest(), info)
    return 0


if __name__ == "__main__":
    sys.exit(main())
