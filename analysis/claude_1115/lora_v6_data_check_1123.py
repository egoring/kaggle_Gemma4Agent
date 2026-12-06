#!/usr/bin/env python3
"""What the LoRA v6 training file (built by the team on 2026-11-23 23:39 KST) puts loss on.  Written 2026-11-23 23:45 KST.

Run from the repository root (read-only; counts only, no teacher text and no file names are printed; the inputs are built
from downloaded data, hence -I):
  python3 -I analysis/claude_1115/lora_v6_data_check_1123.py . > analysis/claude_1115/lora_v6_data_check_1123_out.txt

Inputs
  analysis/lora_v6/build_report.json                 the team's own build report
  data/lora_v6_build/render_8192/train.jsonl         the rendered training windows: [text, loss flag] segments
  data/lora_v5_src/restored.jsonl                    the 593 teacher runs (tool and position of every step)
"""
import collections
import json
import os
import re
import statistics as st
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
REP = json.load(open(os.path.join(ROOT, "analysis/lora_v6/build_report.json")))
TEST = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*$|_test\.py$|(^|/)conftest\.py$", re.I)

print("1) the team's build report")
t = REP["trained_teacher_steps"]
print(f"   teacher steps with loss: {t['total']} of {REP['funnel']['steps_total']}; by tool: {dict(sorted(t['by_tool'].items()))}")
print(f"   by tool and status of the file in the final patch: {dict(sorted(t['by_tool_and_patch_file_status'].items()))}")
print(f"   by tool and kind of path (the report's own classes): {dict(sorted(t['by_tool_and_path_kind_report_only'].items()))}")
w = REP["windows"]
print(f"   windows per epoch: teacher {w['teacher']}, the base model's own {w['native_unique']} x {w['native_repeat']}")
print(f"   the report's D1 flags: {REP['d1']}")
print()

print("2) the training file: where the loss characters are")
call = collections.Counter(); ncall = collections.Counter(); kind_n = collections.Counter(); kind_c = collections.Counter()
other_c = other_n = nat_c = nat_n = tea_w = nat_w = 0
ep_src = set(); ep_all = set()
with open(os.path.join(ROOT, "data/lora_v6_build/render_8192/train.jsonl"), encoding="utf-8") as f:
    for line in f:
        win = json.loads(line)
        teacher = "steps" in win
        tea_w += teacher; nat_w += (not teacher)
        if teacher:
            ep_all.add(win["instance_id"])
        for text, loss in win["segments"]:
            if not loss:
                continue
            if not teacher:
                nat_c += len(text); nat_n += 1
                continue
            m = re.search(r"call:(\w+)\{", text)
            if not m:
                other_c += len(text); other_n += 1          # the thought before a call, and the stop token after it
                continue
            tool = m.group(1)
            call[tool] += len(text); ncall[tool] += 1
            if tool in ("edit_file", "write_file"):
                pm = re.search(r"filepath[^A-Za-z0-9/._-]{1,12}(/workspace/)?([A-Za-z0-9/._-]+)", text)
                rel = pm.group(2) if pm else ""
                kind = "no path read" if not rel else "test path" if TEST.search(rel) else "top-level file" if "/" not in rel else "nested, not a test path"
                kind_n[(tool, kind)] += 1; kind_c[(tool, kind)] += len(text)
                if tool == "edit_file" and kind == "nested, not a test path":
                    ep_src.add(win["instance_id"])
calls = sum(call.values()); tea = calls + other_c
print(f"   windows read: teacher {tea_w}, the base model's own {nat_w}")
print(f"   teacher loss characters {tea}: calls {calls}, thoughts and stop tokens {other_c} ({other_n} segments)")
for tool in sorted(call):
    print(f"      call {tool:13s} {ncall[tool]:5d} calls, {call[tool]:8d} characters = {100 * call[tool] / calls:5.1f}% of the call characters")
for (tool, kind) in sorted(kind_n):
    print(f"      {tool:11s} | {kind:24s} {kind_n[(tool, kind)]:5d} calls, {kind_c[(tool, kind)]:8d} characters = {100 * kind_c[(tool, kind)] / calls:5.1f}%")
print(f"   the base model's own loss characters {nat_c} ({nat_n} segments); teacher share of all loss characters {100 * tea / (tea + nat_c):.1f}%")
print()

print("3) where those steps stand in a teacher run (calls made before the step; all 593 runs)")
pos = collections.defaultdict(list)
for line in open(os.path.join(ROOT, "data/lora_v5_src/restored.jsonl"), encoding="utf-8"):
    for s in json.loads(line)["steps"]:
        pos[s["tool"]].append(s["k"])
for tool in ("edit_file", "write_file", "submit_patch"):
    p = sorted(pos[tool])
    print(f"   {tool:13s} n {len(p):5d}; calls before it p10 / median / p90: {p[len(p) // 10]} / {st.median(p):g} / {p[9 * len(p) // 10]}; "
          f"with 28 or more calls before it {sum(1 for x in p if x >= 28)} ({100 * sum(1 for x in p if x >= 28) / len(p):.1f}%); with 7 or fewer {sum(1 for x in p if x <= 7)}")
print()

print("4) if loss were kept only on edit_file calls to a nested file that is not on a test path")
n = kind_n[("edit_file", "nested, not a test path")]
print(f"   calls left: {n} of {sum(ncall.values())} ({100 * n / sum(ncall.values()):.1f}%); teacher runs with at least one such call: {len(ep_src)} of {len(ep_all)}")
print(f"   their share of today's call characters: {100 * kind_c[('edit_file', 'nested, not a test path')] / calls:.1f}%")
print("   (the path is read from the rendered call with a pattern; 'new file or not' is in the team's report, section 1)")
