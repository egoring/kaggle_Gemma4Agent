#!/usr/bin/env python3
"""check_mountcheck.py — local checks of kernels/lora_v5_ds_mountcheck (card t_c991d176, review round 1). No Kaggle call, no upload, no push.

  python3 src/lora_v5/check_mountcheck.py static   MC_KERNEL_DIR TRAIN_KERNEL_DIR DATASET_DIR
  python3 src/lora_v5/check_mountcheck.py selftest MC_KERNEL_DIR DATASET_DIR SCRATCH_DIR

static   : metadata (CPU, internet off, private, only the v5 dataset), kernel dir holds 2 files, EXPECT constants == the local dataset files,
           glob pattern == the one in the TPU kernel, compile() of the script.
selftest : runs the script against fake /kaggle/input trees made in SCRATCH_DIR (MC_INPUT_ROOT / MC_OUT):
           PASS    a copy of data/lora_v5_ds placed as input/datasets/weense/gemma4-lora-v5-data/
           FAIL x4 1 byte flipped (same size) / 0 B train file / valid file missing / dataset mounted under another slug (v4)
Prints stable lines only (no temp paths, no times) so the committed output file is reproducible. Exit 1 if any expectation is wrong.
"""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

FILES = ("manifest.json", "think8k_train.jsonl", "think8k_valid.jsonl")
SLUG_DIR = ("input", "datasets", "weense", "gemma4-lora-v5-data")
bad = 0


def say(ok, msg):
    global bad
    print(("ok   " if ok else "FAIL ") + msg)
    bad += 0 if ok else 1


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""):
            h.update(c)
    return h.hexdigest()


def read_expect(script):
    tree = ast.parse(open(script).read())
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "EXPECT" for t in n.targets):
            return ast.literal_eval(n.value)
    raise SystemExit("EXPECT not found in " + script)


def static(mc, train, ds):
    script = os.path.join(mc, "lora_v5_ds_mountcheck.py")
    md = json.load(open(os.path.join(mc, "kernel-metadata.json")))
    want = {"id": "weense/gemma4-lora-v5-ds-mountcheck", "kernel_type": "script", "language": "python", "code_file": "lora_v5_ds_mountcheck.py",
            "is_private": True, "enable_gpu": False, "enable_tpu": False, "enable_internet": False,
            "dataset_sources": ["weense/gemma4-lora-v5-data"], "model_sources": [], "competition_sources": [], "kernel_sources": []}
    for k, v in want.items():
        say(md.get(k) == v, f"metadata {k} = {md.get(k)!r}")
    say("machine_shape" not in md and "docker_image" not in md, "metadata has no machine_shape / docker_image (default CPU image, no accelerator)")
    say(sorted(os.listdir(mc)) == ["kernel-metadata.json", "lora_v5_ds_mountcheck.py"], f"kernel dir holds only the 2 files: {sorted(os.listdir(mc))}")
    exp = read_expect(script)
    say(sorted(exp) == sorted(FILES), f"EXPECT names = {sorted(exp)}")
    for name in FILES:
        p = os.path.join(ds, name)
        got = {"size": os.path.getsize(p), "sha256": sha(p)}
        say(exp.get(name) == got, f"EXPECT {name} == local file ({got['size']} B, {got['sha256'][:12]}...)")
    src = open(script).read()
    m = re.search(r'pattern = f"([^"]+)"', src)
    k = re.search(r'find_one\(f"([^"]+manifest\.json)"\)', open(os.path.join(train, "kernel.py")).read())
    slug = re.search(r'^SLUG = "([^"]+)"', src, re.M)
    dslug = re.search(r"^DATA_SLUG = '([^']+)'", open(os.path.join(train, "kernel.py")).read(), re.M)
    say(bool(m and k and slug and dslug) and slug.group(1) == dslug.group(1), f"slug {slug.group(1) if slug else None} == TPU kernel DATA_SLUG {dslug.group(1) if dslug else None}")
    say(bool(m and k) and m.group(1).replace("{SLUG}", "{DATA_SLUG}") == k.group(1), f"glob {m.group(1) if m else None} == TPU kernel glob {k.group(1) if k else None} (SLUG <-> DATA_SLUG)")
    try:
        compile(src, script, "exec")          # same syntax check as py_compile, writes no .pyc into the kernel dir
        say(True, "compile() of lora_v5_ds_mountcheck.py (python " + ".".join(map(str, sys.version_info[:3])) + ")")
    except SyntaxError as e:
        say(False, f"compile(): {e}")


def run_case(script, root, out):
    env = dict(os.environ, MC_INPUT_ROOT=root, MC_OUT=out)
    p = subprocess.run([sys.executable, script], env=env, capture_output=True, text=True)
    res = json.load(open(os.path.join(out, "mountcheck.json")))
    return p.returncode, res


def summary(rc, res):
    files = " ".join(f"{r['name']}:{'match' if r['match'] else 'DIFF'}:{r['size']}" for r in res["files"]) or "(no files compared)"
    return f"exit={rc} ok={res['ok']} glob_hits={len(res['glob_hits'])} | {files} | errors={len(res['errors'])}"


def selftest(mc, ds, scratch):
    script = os.path.join(mc, "lora_v5_ds_mountcheck.py")
    shutil.rmtree(scratch, ignore_errors=True)

    def tree(case, slug_dir=SLUG_DIR, copy=()):
        d = os.path.join(scratch, case, *slug_dir)
        os.makedirs(d)
        for f in FILES:
            src, dst = os.path.abspath(os.path.join(ds, f)), os.path.join(d, f)
            if f in copy:
                shutil.copyfile(src, dst)      # real copy
            else:
                os.symlink(src, dst)           # saves 0.2 GB of disk; the case then replaces the file it wants to break
        return d, os.path.join(scratch, case, "input")

    # PASS: a real copy of the three files in the Kaggle mount layout
    d, root = tree("pass", copy=FILES)
    rc, res = run_case(script, root, os.path.join(scratch, "pass", "out"))
    print("PASS case  (copy of data/lora_v5_ds mounted as /kaggle/input/datasets/weense/gemma4-lora-v5-data):", summary(rc, res))
    say(rc == 0 and res["ok"] is True and all(r["match"] for r in res["files"]) and len(res["files"]) == 3, "PASS case: exit 0, ok true, 3/3 files match")
    # FAIL 1: one byte flipped, same size
    d, root = tree("flip")
    os.remove(os.path.join(d, "manifest.json")); shutil.copyfile(os.path.join(ds, "manifest.json"), os.path.join(d, "manifest.json"))
    with open(os.path.join(d, "manifest.json"), "r+b") as f:
        f.seek(100); b = f.read(1); f.seek(100); f.write(b"X" if b != b"X" else b"Y")
    rc, res = run_case(script, root, os.path.join(scratch, "flip", "out"))
    print("FAIL case 1 (manifest.json, 1 byte flipped, same size):", summary(rc, res))
    say(rc == 1 and res["ok"] is False and [r["name"] for r in res["files"] if not r["match"]] == ["manifest.json"]
        and res["files"][0]["size"] == res["files"][0]["expected_size"], "FAIL case 1: exit 1, ok false, only manifest.json differs, size equal (caught by sha256)")
    # FAIL 2: 0 B train file
    d, root = tree("zero")
    os.remove(os.path.join(d, "think8k_train.jsonl")); open(os.path.join(d, "think8k_train.jsonl"), "w").close()
    rc, res = run_case(script, root, os.path.join(scratch, "zero", "out"))
    print("FAIL case 2 (think8k_train.jsonl 0 B):", summary(rc, res))
    say(rc == 1 and res["ok"] is False and [r["name"] for r in res["files"] if not r["match"]] == ["think8k_train.jsonl"], "FAIL case 2: exit 1, ok false, only the train file differs")
    # FAIL 3: valid file absent
    d, root = tree("missing")
    os.remove(os.path.join(d, "think8k_valid.jsonl"))
    rc, res = run_case(script, root, os.path.join(scratch, "missing", "out"))
    print("FAIL case 3 (think8k_valid.jsonl missing):", summary(rc, res))
    say(rc == 1 and res["ok"] is False and any("missing" in e for e in res["errors"]), "FAIL case 3: exit 1, ok false, 'missing' reported")
    # FAIL 4: the right bytes mounted under another dataset name (v4 slug): the glob must not find them
    d, root = tree("wrongslug", slug_dir=("input", "datasets", "weense", "gemma4-lora-v4-data"))
    rc, res = run_case(script, root, os.path.join(scratch, "wrongslug", "out"))
    print("FAIL case 4 (files mounted under gemma4-lora-v4-data):", summary(rc, res))
    say(rc == 1 and res["ok"] is False and len(res["glob_hits"]) == 0 and res["files"] == [], "FAIL case 4: exit 1, ok false, glob finds 0 manifests")
    shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "static":
        static(*sys.argv[2:5])
    elif mode == "selftest":
        selftest(*sys.argv[2:5])
    else:
        raise SystemExit("unknown mode " + mode)
    print("MOUNTCHECK", mode.upper(), "PASS" if bad == 0 else f"FAIL ({bad})")
    sys.exit(1 if bad else 0)
