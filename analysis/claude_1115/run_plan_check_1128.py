#!/usr/bin/env python3
"""Checks of the plan for 2026-11-28 09:05 KST (same-kernel A/B v12 against v10 on the 108 V4 tasks) that can be made from the
repository alone, before the push.  Written 2026-11-28 01:50 KST at the user's request to verify the plan.

Run from the repository root (python3 standard library; writes only into a temporary directory outside the repository):
  python3 -I analysis/claude_1115/run_plan_check_1128.py . > analysis/claude_1115/run_plan_check_1128_out.txt

Typed in from the plan (outbox gemma4_1128_0900 file, written 11/28 01:15 KST):
  kernel files, first 8 hex digits of sha256: v4ab12_k1.py e917b8ed, its metadata 9cdb3a89, v4ab12_k2.py 3837120a, its metadata 0a7a4ddd
  bundles: v10_temp10 b217467b..., v12_noscratch f027ff6e...; they differ in one prompt line
  k1 = tasks 0..53 in the order v10 -> v12, k2 = tasks 54..107 in the order v12 -> v10
  limits: one task 13 minutes, one arm 315 minutes, the kernel 690 minutes
  metadata: private, internet off, GPU, NvidiaL4
  kernel files committed in d5b7c5e, none of them changed since
  judging: PASS = W - L >= 3 and one-sided sign test p < 0.10; HARM = L - W >= 3 and p < 0.10; unverified below 81 pairs or
  from 10 harness errors

The first two checks of section 1 are the two git commands the push job itself runs before pushing (job text read 11/28 01:41 KST).
Section 7 checks which way the summary script counts a win: the kernel writes the v12 arm under the key "v12", the script's second slot.

Not checked here: the push job and its time, the Kaggle side (both read separately, see the note of 11/28), the 167 tests and the dry runs.
"""
import ast
import difflib
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.abspath(sys.argv[1])
EXP = {"kernels/v4ab12_k1/v4ab12_k1.py": "e917b8ed", "kernels/v4ab12_k1/kernel-metadata.json": "9cdb3a89",
       "kernels/v4ab12_k2/v4ab12_k2.py": "3837120a", "kernels/v4ab12_k2/kernel-metadata.json": "0a7a4ddd"}
V10, V12 = "b217467b", "f027ff6e"
COMMIT = "d5b7c5e"
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"[{'ok' if ok else 'NO'}] {name}" + (f"  ({detail})" if detail else ""))


def sha(path):
    return hashlib.sha256(open(os.path.join(ROOT, path), "rb").read()).hexdigest()


def consts(path):
    src = open(os.path.join(ROOT, path), encoding="utf-8").read()
    names = {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            n = node.targets[0].id
            try:
                names[n] = ast.literal_eval(node.value)
            except Exception:
                if n == "BUNDLE_FILES" and isinstance(node.value, ast.Dict):
                    names[n] = {(names[k.id] if isinstance(k, ast.Name) else ast.literal_eval(k)): ast.literal_eval(v) for k, v in zip(node.value.keys, node.value.values)}
                elif n == "TOTAL_LIMIT" or n == "TASK_WALL_CAP":
                    names[n] = eval(compile(ast.Expression(node.value), "x", "eval"), {"__builtins__": {}})      # plain arithmetic such as 690 * 60
    return names


def git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True).stdout.rstrip("\n")


print("1) files")
for p, want in EXP.items():
    got = sha(p)
    check(f"{p} sha256 starts with {want}", got.startswith(want), got[:16])
check(f"last commit that touched the two kernel folders is {COMMIT}", git("log", "-1", "--format=%h", "--", "kernels/v4ab12_k1", "kernels/v4ab12_k2") == COMMIT)
check("no uncommitted change in the two kernel folders", git("status", "--porcelain", "--", "kernels/v4ab12_k1", "kernels/v4ab12_k2") == "")
dirty = [l for l in git("status", "--porcelain").splitlines() if not l.startswith("??")]
print(f"     note: tracked files modified elsewhere in the repository: {len(dirty)} ({', '.join(l[3:] for l in dirty)}); HEAD is {git('rev-parse', '--short', 'HEAD')}")

print("\n2) metadata")
m1 = json.load(open(os.path.join(ROOT, "kernels/v4ab12_k1/kernel-metadata.json")))
m2 = json.load(open(os.path.join(ROOT, "kernels/v4ab12_k2/kernel-metadata.json")))
mp = json.load(open(os.path.join(ROOT, "kernels/v4full_v78_k1/kernel-metadata.json")))
for m, tag in ((m1, "k1"), (m2, "k2")):
    check(f"{tag}: private, internet off, GPU on, TPU off, machine NvidiaL4",
          m["is_private"] is True and m["enable_internet"] is False and m["enable_gpu"] is True and m["enable_tpu"] is False and m["machine_shape"] == "NvidiaL4")
    check(f"{tag}: no kernel sources (no adapter notebook attached)", m["kernel_sources"] == [])
    same = all(m[k] == mp[k] for k in ("dataset_sources", "competition_sources", "model_sources", "docker_image", "machine_shape", "language", "kernel_type"))
    check(f"{tag}: data set, competition, model, docker image and machine equal to the kernel that ran on 11/26", same)
check("k1 and k2 differ only in id, title and code file", {k for k in m1 if m1[k] != m2[k]} == {"id", "title", "code_file"})

print("\n3) kernel constants (read with ast, the kernel is not executed)")
k1, k2 = consts("kernels/v4ab12_k1/v4ab12_k1.py"), consts("kernels/v4ab12_k2/v4ab12_k2.py")
p1, p2 = consts("kernels/v4full_v78_k1/v4full_v78_k1.py"), consts("kernels/v4full_v78_k2/v4full_v78_k2.py")
v4 = open(os.path.join(ROOT, "data/valset/valset_v4.txt")).read().split()
check("k1 and k2 hold 54 tasks each, no task twice, together exactly the 108 tasks of valset_v4",
      len(k1["TASK_IDS"]) == len(k2["TASK_IDS"]) == 54 and not set(k1["TASK_IDS"]) & set(k2["TASK_IDS"]) and set(k1["TASK_IDS"]) | set(k2["TASK_IDS"]) == set(v4) and len(v4) == 108)
check("same tasks in the same order as the kernels of 11/26 (k1 with k1, k2 with k2)", k1["TASK_IDS"] == p1["TASK_IDS"] and k2["TASK_IDS"] == p2["TASK_IDS"])
check("order offsets 0 and 54", k1["ORDER_OFFSET"] == 0 and k2["ORDER_OFFSET"] == 54)
check("arm order k1 v10 -> v12, k2 v12 -> v10", k1["ARM_ORDER"] == ["base", "v12"] and k2["ARM_ORDER"] == ["v12", "base"], f"{k1['ARM_ORDER']} / {k2['ARM_ORDER']}")
lim = k1["LIMITS_MIN"]
check("limits: task 13 min, each harness arm 315 min, kernel 690 min, equal in k1, k2 and the kernels of 11/26",
      k1["TASK_WALL_CAP"] == 13 * 60 and lim["harness_first"] == lim["harness_second"] == 315 and k1["TOTAL_LIMIT"] == 690 * 60 and k1["LIMITS_MIN"] == k2["LIMITS_MIN"] == p1["LIMITS_MIN"],
      f"stage caps add up to {sum(lim.values())} min")
check("pinned bundle sha in both kernels: v10 b217467b, v12 f027ff6e", all(k["BASE_SHA"].startswith(V10) and k["CAND_SHA"].startswith(V12) for k in (k1, k2)))

print("\n4) the bundles inside the kernels")
BF = k1["BUNDLE_FILES"]
check("embedded bundles identical in k1 and k2", BF == k2["BUNDLE_FILES"])
for arm, d, want in (("base", "submissions/v10_temp10", k1["BASE_SHA"]), ("v12", "submissions/v12_noscratch", k1["CAND_SHA"])):
    disk = {}
    for root, _, fs in os.walk(os.path.join(ROOT, d)):
        for f in fs:
            p = os.path.join(root, f)
            disk[os.path.relpath(p, os.path.join(ROOT, d))] = open(p, encoding="utf-8").read()
    check(f"{arm}: embedded files byte-identical to {d}/", BF[arm] == disk, f"{len(disk)} files")
    check(f"{arm}: {d}.zip has the pinned sha256", sha(d + ".zip") == want, f"{os.path.getsize(os.path.join(ROOT, d + '.zip'))} bytes")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:                       # the kernel's own procedure (stage B)
        for name, text in sorted(BF[arm].items()):
            zi = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3
            zi.external_attr = 0o644 << 16
            z.writestr(zi, text.encode("utf-8"))
    check(f"{arm}: the zip rebuilt here by the kernel's procedure has the pinned sha256 (the kernel aborts if it does not)", hashlib.sha256(buf.getvalue()).hexdigest() == want)
diff = [f for f in sorted(set(BF["base"]) | set(BF["v12"])) if BF["base"].get(f) != BF["v12"].get(f)]
dl = [l for f in diff for l in difflib.unified_diff(BF["base"][f].splitlines(), BF["v12"][f].splitlines(), lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
check("the two arms differ in one file and one added line (prompts/system.md)", diff == ["prompts/system.md"] and len(dl) == 1 and dl[0].startswith("+"), f"{diff}, {len(dl)} line")

print("\n5) the generator gives the same bytes again (run into a temporary directory)")
tmp = tempfile.mkdtemp(prefix="v4ab12_again_")
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
for st in ("ab12", "all", "one"):
    subprocess.run([sys.executable, os.path.join(ROOT, "src/make_v4sub_v78_kernel.py"), "--set", st, "--out-root", tmp], capture_output=True, text=True, env=env, cwd=ROOT)
names = sorted(os.listdir(tmp))
same = [(n, f) for n in names for f in (n + ".py", "kernel-metadata.json")
        if os.path.exists(os.path.join(ROOT, "kernels", n, f)) and open(os.path.join(ROOT, "kernels", n, f), "rb").read() == open(os.path.join(tmp, n, f), "rb").read()]
check("the two new kernels regenerate byte-identically", all((n, f) in same for n in ("v4ab12_k1", "v4ab12_k2") for f in (n + ".py", "kernel-metadata.json")))
old = [n for n in names if not n.startswith("v4ab12")]
check(f"the {len(old)} older kernels regenerate byte-identically ({2 * len(old)} files)", all((n, f) in same for n in old for f in (n + ".py", "kernel-metadata.json")))

print("\n6) the judging function against an independent implementation")
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, "analysis"), os.path.join(ROOT, "src")]
try:
    import v4sub_v78_summary as S

    def mine(n_pairs, w, l, herr):
        n = w + l
        p = sum(math.comb(n, k) for k in range(w, n + 1)) / 2 ** n if n else 1.0
        ph = sum(math.comb(n, k) for k in range(l, n + 1)) / 2 ** n if n else 1.0
        if n_pairs < 81 or herr >= 10:
            return "미검증"
        return "PASS" if (w - l >= 3 and p < 0.10) else "HARM" if (l - w >= 3 and ph < 0.10) else "차이 없음"

    bad = n = 0
    for w in range(16):
        for l in range(16):
            for npairs, herr in ((108, 0), (81, 0), (80, 0), (108, 9), (108, 10)):
                n += 1
                bad += S.judge(npairs, w, l, True, n_total=108, harness_errors=herr, max_harness_errors=S.HARNESS_ERR_LIMIT)["verdict"] != mine(npairs, w, l, herr)
    check(f"judge() agrees on {n} cases (W, L from 0 to 15; 108, 81 and 80 pairs; 0, 9 and 10 harness errors)", bad == 0, f"{bad} differences")
    g = {(w, l): S.judge(108, w, l, True, n_total=108, harness_errors=0, max_harness_errors=10)["verdict"] for w in range(16) for l in range(16)}
    print("     smallest splits that give PASS (W-L): " + ", ".join(f"{w}-{l}" for l in range(6) for w in range(16) if g[(w, l)] == "PASS" and g.get((w - 1, l)) != "PASS")
          + "; HARM is the mirror image")
    check("constants: 3 / 0.10 / 3 / 0.10, 81 pairs, 10 harness errors", (S.PASS_DELTA, S.PASS_P, S.HARM_LMW, S.HARM_P, S.min_pairs_for(108), S.HARNESS_ERR_LIMIT) == (3, 0.10, 3, 0.10, 81, 10))
except Exception as e:  # noqa: BLE001
    check("judging module could be imported", False, repr(e)[:120])

print("\n7) which way a win is counted (synthetic records; nothing is read from results)")
try:
    tasks = ["t1", "t2", "t3", "t4"]
    kern = [{"dir": "k1", "records": [{"instance_id": "t1", "bundle": "base", "tag": "b"}, {"instance_id": "t1", "bundle": "v12", "tag": "c"},
                                      {"instance_id": "t2", "bundle": "v12", "tag": "c"}, {"instance_id": "t2", "bundle": "base", "tag": "b"}]},
            {"dir": "k2", "records": [{"instance_id": "t3", "bundle": "v12", "tag": "c"}, {"instance_id": "t3", "bundle": "base", "tag": "b"},
                                      {"instance_id": "t4", "bundle": "base", "tag": "b"}, {"instance_id": "t4", "bundle": "v12", "tag": "c"}]}]
    rec = S.collect_ab(kern, tasks, "v12")
    check("collect_ab puts the v10 records in the first slot and the v12 records in the second", sorted(rec) == ["base", "v78"] and len(rec["base"]) == len(rec["v78"]) == 4
          and all(r["tag"] == "b" for r in rec["base"]) and all(r["tag"] == "c" for r in rec["v78"]))
    check("a task only the second slot solves is a W, a task only v10 solves is an L", S.pair_outcomes({"a": (False, True), "b": (True, False), "c": (True, False)}) == (1, 2, 0, 0))
    jv = lambda w, l, ok=True: S.judge(108, w, l, ok, n_total=108, harness_errors=0, max_harness_errors=10)["verdict"]
    check("W7 L2 -> PASS, W2 L7 -> HARM, W2 L8 -> HARM, W3 L3 -> no difference, W7 L2 with a failed kernel check -> unverified",
          (jv(7, 2), jv(2, 7), jv(2, 8), jv(3, 3), jv(7, 2, False)) == ("PASS", "HARM", "HARM", "차이 없음", "미검증"))
except Exception as e:  # noqa: BLE001
    check("direction check ran", False, repr(e)[:160])

print(f"\n{sum(RES)} of {len(RES)} checks ok")
