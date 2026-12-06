#!/usr/bin/env python3
"""tpu_report.py — prints parts of analysis/lora_v5/tpu_kernel_check.json / tpu_dataset_check.json for src/lora_v5/tpu_prep_checks.sh.

  python3 src/lora_v5/tpu_report.py ok FILE | static KERNEL_CHECK_JSON MANIFEST_JSON | compile KERNEL_CHECK_JSON
"""
import json
import sys

mode, f = sys.argv[1], sys.argv[2]
d = json.load(open(f))
if mode == "ok":
    print(d["ok"])
elif mode == "compile":
    print("compile() of kernel.py + embedded files:", d["compile_ok"])
elif mode == "static":
    for x in d["embedded_train_py_lines_naming_the_data_files"]:
        print(x)
    m = json.load(open(sys.argv[3]))["variants"][d["trainer_variant"]]
    print("--")
    print("variant", d["trainer_variant"], "| manifest train", m["train"], "valid", m["valid"], "| folder files", d["dataset_folder_files"], "| glob ->", d["glob_finds_manifest_dir_under_v5_slug"])
else:
    raise SystemExit("unknown mode " + mode)
