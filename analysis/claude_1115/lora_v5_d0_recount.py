"""Independent recount of the LoRA v5 stage-0 (D0) result, and what the restored teacher text looks like.  Written 2026-11-21.
Read-only.  Counts and character lengths only (no teacher text is printed except the three-word openings of short notes, as a tally).
Inputs made by the team's stage 0:  data/lora_v5_src/restored.jsonl (one row per aligned episode; steps[].parts[].text is the restored text)
Other inputs: the kit files (error observations), LoRA v3's training render and build report (window and token scale).
  python3 -I analysis/claude_1115/lora_v5_d0_recount.py . > analysis/claude_1115/lora_v5_d0_recount_out.txt

 1  the D0 numbers, recounted
 2  how long the restored text is, by tool
 3  where in an episode the teacher edits
 4  what each way of going on would train, and the size of the training run
 5  the same lengths for the base model's own thoughts (the kit's native resolved episodes), side by side with the teacher's text
 6  scaffolding in the teacher's text, and the training set after the cleaning rules of the amended instruction
"""
import collections, json, os, re, statistics as st, sys
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
rows = [json.loads(l) for l in open(os.path.join(ROOT, "data", "lora_v5_src", "restored.jsonl"), "rb")]
def text_of(s): return "\n".join((pt.get("text") or "") for pt in s["parts"]).strip()
def has_think(s): return any(pt.get("src") == "think" and (pt.get("text") or "").strip() for pt in s["parts"])
def q(xs, f):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(f * len(xs)))] if xs else None
def pct(a, b): return f"{100.0 * a / b:.2f}%"

# error observations, from the kit rows, with the rule LoRA v3 / v4 used to mask a step:
# status "error" and the vendored kit's curate.tool_error (a wrong call, not an expected failure such as a failing test).
# curate.py imports the standard library only; it is loaded by path, nothing else of the kit is imported.
import importlib.util
_sp = importlib.util.spec_from_file_location("curate_standalone", os.path.join(ROOT, "vendor", "gemma4_swe_kit_tpu", "src", "gemma4_swe_kit", "distill", "curate.py"))
KC = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(KC)
KIT = os.path.join(ROOT, "data", "lora_v3_kit"); want = {r["id"] for r in rows}; err = {}
for part in range(4):
    with open(os.path.join(KIT, f"lora_external_B.part{part:03d}.jsonl"), "rb") as f:
        for line in f:
            d = json.loads(line)
            if d["id"] not in want: continue
            ms = d["messages"]; k = -1; e = set()
            for i, m in enumerate(ms):
                if m["role"] == "assistant" and m.get("tool_calls"):
                    k += 1
                    if i + 1 >= len(ms) or ms[i + 1]["role"] != "tool": continue
                    fn = m["tool_calls"][0]["function"]; args = fn["arguments"]
                    try:
                        args = json.loads(args) if isinstance(args, str) else args
                        res = json.loads(ms[i + 1]["content"])
                    except Exception: continue
                    if isinstance(res, dict) and res.get("status") == "error" and KC.tool_error(fn["name"], args, res): e.add(k)
            err[d["id"]] = (e, k + 1)

print("1) D0, recounted")
steps = [(r, s) for r in rows for s in r["steps"]]; n_all = len(steps)
with_t = [(r, s) for r, s in steps if text_of(s)]
print(f"   aligned episodes in the file {len(rows)}; kit rows found for them {len(err)}; step counts equal to the kit's {sum(1 for r in rows if err[r['id']][1] == len(r['steps']))}/{len(rows)}")
print(f"   all steps {n_all}; with restored text {len(with_t)} = {pct(len(with_t), n_all)}")
n_err = sum(len(err[r["id"]][0]) for r in rows)
tr = [(r, s) for r, s in steps if s["k"] not in err[r["id"]][0]]; tr_t = [(r, s) for r, s in tr if text_of(s)]
print(f"   steps that end in an error observation {n_err}; trainable steps {len(tr)}; trainable with text {len(tr_t)} = {pct(len(tr_t), len(tr))}   (gate: >= 80%)")
print(f"   kinds of step: text from a think call {sum(1 for r, s in steps if has_think(s))}, prose only {sum(1 for r, s in with_t if not has_think(s))}, nothing {n_all - len(with_t)}")
sh = sorted(sum(1 for s in r["steps"] if text_of(s)) / len(r["steps"]) for r in rows)
print(f"   share of steps with text per episode: min {sh[0]:.3f}, p10 {q(sh, .1):.3f}, median {q(sh, .5):.3f}, max {sh[-1]:.3f}")
print("   episodes kept if those with too many empty steps are dropped (cap on the empty share -> episodes, steps, share with text among them)")
for cap in (0.20, 0.25, 0.30, 0.35, 0.40, 1.01):
    keep = [r for r in rows if sum(1 for s in r["steps"] if not text_of(s)) / len(r["steps"]) <= cap]
    ns = sum(len(r["steps"]) for r in keep); nw = sum(1 for r in keep for s in r["steps"] if text_of(s))
    print(f"      <= {min(cap, 1.0):.2f}: {len(keep):4d} episodes, {ns:6d} steps, {pct(nw, ns)}")

print("\n2) length of the restored text, in characters")
allL = [len(text_of(s)) for r, s in with_t]
print(f"   all steps with text: total {sum(allL)}, p10 {q(allL, .1)}, median {q(allL, .5)}, p75 {q(allL, .75)}, p90 {q(allL, .9)}, mean {st.mean(allL):.0f}")
th = [len(text_of(s)) for r, s in with_t if has_think(s)]; co = [len(text_of(s)) for r, s in with_t if not has_think(s)]
print(f"   steps with think-call text {len(th)}: median {q(th, .5)}, total {sum(th)}")
print(f"   steps with prose only {len(co)}: p10 {q(co, .1)}, median {q(co, .5)}, p75 {q(co, .75)}, p90 {q(co, .9)}, total {sum(co)}")
for thr in (100, 200, 400):
    n = sum(x >= thr for x in allL); print(f"   steps with >= {thr} characters: {n} = {pct(n, n_all)} of all steps, {pct(n, len(allL))} of the steps with text")
print("   tool            steps  with text   share    p10 / median / p90    >= 200 characters (of all steps of that tool)")
bt = collections.defaultdict(lambda: [0, []])
for r, s in steps:
    bt[s["tool"]][0] += 1; t = text_of(s)
    if t: bt[s["tool"]][1].append(len(t))
for t, (n, ls) in sorted(bt.items(), key=lambda kv: -kv[1][0]):
    print(f"   {t:14s} {n:6d}   {len(ls):6d}   {pct(len(ls), n):>7s}   {q(ls, .1):5d} / {q(ls, .5):5d} / {q(ls, .9):5d}    {sum(x >= 200 for x in ls):5d} = {pct(sum(x >= 200 for x in ls), n)}")
op = collections.Counter(" ".join(text_of(s).split()[:3]).lower() for r, s in with_t if len(text_of(s)) < 200)
short_n = sum(1 for x in allL if x < 200)
print(f"   the {short_n} texts under 200 characters: most common first three words " + ", ".join(f"'{k}' {v}" for k, v in op.most_common(8)))
CPT = 3.91
print(f"   at {CPT} characters per token (LoRA v3 corpus): median {q(allL, .5) / CPT:.0f} tokens per step with text, prose-only median {q(co, .5) / CPT:.0f}; the base model's own thought was 164 tokens at the median in the v3 check")

print("\n3) where the teacher edits (call index counted from 1)")
fe = [min(s["k"] for s in r["steps"] if s["tool"] in ("edit_file", "write_file")) + 1 for r in rows if any(s["tool"] in ("edit_file", "write_file") for s in r["steps"])]
f2 = [min(s["k"] for s in r["steps"] if s["tool"] == "edit_file") + 1 for r in rows if any(s["tool"] == "edit_file" for s in r["steps"])]
ln = [len(r["steps"]) for r in rows]
print(f"   first write_file or edit_file: p10 {q(fe, .1)}, median {q(fe, .5)}, p90 {q(fe, .9)} ({len(fe)} episodes); first edit_file: p10 {q(f2, .1)}, median {q(f2, .5)}, p90 {q(f2, .9)} ({len(f2)} episodes)")
print(f"   steps per episode: min {min(ln)}, median {q(ln, .5)}, max {max(ln)}; episodes whose first edit_file comes after call 20: {sum(x > 20 for x in f2)}, after call 28: {sum(x > 28 for x in f2)}")

print("\n4) what each way of going on would train")
def comp(sel): return ", ".join(f"{t} {c}" for t, c in collections.Counter(s["tool"] for r, s in sel).most_common())
a = tr_t; print(f"   every step with text (all {len(rows)} episodes): {len(a)} steps = {pct(len(a), len(tr))} of the trainable steps; {comp(a)}")
b = [(r, s) for r, s in tr_t if has_think(s) or len(text_of(s)) >= 200]; print(f"   only steps with think-call text or >= 200 characters: {len(b)} steps = {pct(len(b), len(tr))}; {comp(b)}")
keep = {r["id"] for r in rows if sum(1 for s in r["steps"] if not text_of(s)) / len(r["steps"]) <= 0.25}
c = [(r, s) for r, s in tr_t if r["id"] in keep]; print(f"   only episodes with <= 25% empty steps ({len(keep)} episodes): {len(c)} steps; {comp(c)}")
# size of the run, scaled from LoRA v3 as in lora_sft_design_1121.py
tier = {}
for line in open(os.path.join(ROOT, "analysis", "lora_v3_kit", "instances_train.txt")):
    p = line.rstrip("\n").split("\t")
    if len(p) >= 3: tier[p[0]] = p[1]
rep = json.load(open(os.path.join(ROOT, "analysis", "lora_v3_kit", "build_report.json")))
W = collections.Counter(); CH = collections.Counter(); TRJ = collections.defaultdict(set)
with open(os.path.join(ROOT, "data", "lora_v3_kit_build", "render_8192", "train.jsonl"), "rb") as f:
    for line in f:
        d = json.loads(line); t = tier.get(d["instance_id"]) or tier.get(d["instance_id"].split("#")[0], "?"); W[t] += 1; TRJ[t].add(d["instance_id"])
        CH[t] += sum(len(x[0]) for x in d["segments"])
tok = rep["train"]["stats_train"]["tokens"]; cpt = sum(CH.values()) / tok; scale = len(rows) / len(TRJ["B"]); teach_tok = tok * CH["B"] / sum(CH.values()) * scale
for name, chars in (("design note (4,971,408 characters, the kit's figure)", 4971408), ("text actually attached to steps", sum(allL))):
    add = chars / cpt; w = W["B"] * scale * (1 + add / teach_tok); tot = w + 2736
    print(f"   {name}: teacher windows about {w:.0f}, with native x2 {tot:.0f} windows per epoch, 2 epochs {tot * 2.801 * 2 / 2 / 3600:.2f} h + 0.5 h = {tot * 2.801 / 3600 + 0.5:.2f} h")

print("\n5) the base model's own thoughts (kit native resolved episodes: turns that end in a tool call), next to the teacher's text")
nat = []
with open(os.path.join(KIT, "lora_native_resolved.jsonl"), "rb") as f:
    for line in f:
        d = json.loads(line)
        for t in d["sft_examples"]:
            rm = t.get("response_message") or {}; tc = rm.get("tool_calls") or []
            if tc: nat.append((t.get("turn"), tc[0]["function"]["name"], len((rm.get("reasoning") or rm.get("reasoning_content") or "").strip())))
NL = [x[2] for x in nat]; TL = [len(text_of(s)) for r, s in steps]
def line(name, xs): return f"   {name:34s} n {len(xs):6d}  empty {pct(sum(1 for x in xs if x == 0), len(xs)):>7s}  median {q(xs, .5):5d}  p75 {q(xs, .75):5d}  p90 {q(xs, .9):5d}  mean {st.mean(xs):6.0f}  >=200 chars {pct(sum(1 for x in xs if x >= 200), len(xs)):>7s}"
print(line("base model, every turn", NL)); print(line("teacher, every step", TL)); print(line("teacher, steps with text", allL))
t0 = min(x[0] for x in nat)
print(line("base model, first turn", [x[2] for x in nat if x[0] == t0])); print(line("teacher, first step", [len(text_of(s)) for r, s in steps if s["k"] == 0]))
print(line("base model, later turns", [x[2] for x in nat if x[0] != t0])); print(line("teacher, later steps with text", [len(text_of(s)) for r, s in with_t if s["k"] != 0]))
for tool in ("run_command", "read_file", "edit_file", "write_file", "submit_patch"):
    a = [x[2] for x in nat if x[1] == tool]; b = [len(text_of(s)) for r, s in with_t if s["tool"] == tool]
    print(f"   {tool:13s} base model median {q(a, .5):5d} (n {len(a)}), teacher with text median {q(b, .5):5d} (n {len(b)})")
print(f"   text per episode: base model {sum(NL) / 103:.0f} characters over {len(NL) / 103:.1f} call turns, teacher {sum(TL) / len(rows):.0f} over {n_all / len(rows):.1f} steps")

print("\n6) scaffolding in the teacher's text, and the training set after cleaning")
HEAD = re.compile(r"(?m)^[ \t]*#{1,6}[ \t]*\**[ \t]*Phase[ \t]*\d+[^\n]*\n?")
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")
hh = [(r, s) for r, s in with_t if HEAD.search(text_of(s))]
print(f"   texts with a '# ... Phase N' heading line: {len(hh)} of {len(with_t)} = {pct(len(hh), len(with_t))}; episodes with one {len({r['id'] for r, s in hh})} of {len(rows)}; first steps with one {sum(1 for r, s in hh if s['k'] == 0)} of {len(rows)}")
hd = collections.Counter(re.sub(r"[:.].*", "", m.group(0).strip().lstrip("#* ").lower())[:12] + " " + re.sub(r"^[^a-z]*phase\s*\d+[.:]?\s*", "", m.group(0).strip().lstrip("#* ").lower()).split(":")[0][:22] for r, s in with_t for m in HEAD.finditer(text_of(s)))
print("   most common headings: " + ", ".join(f"'{k}' {v}" for k, v in hd.most_common(8)))
for nm in ("execute_bash", "str_replace_editor", "task_tracker"):
    print(f"   texts naming the teacher's tool {nm}: {sum(1 for r, s in with_t if nm in text_of(s))}")
print(f"   texts with CJK characters: {sum(1 for r, s in with_t if CJK.search(text_of(s)))}; texts containing the episode's own source folder path: {sum(1 for r, s in with_t if r['root'] in text_of(s))}")
def clean(r, s):
    t = text_of(s)
    if CJK.search(t): return ""
    return HEAD.sub("", t).replace(r["root"], "/workspace").strip()
cl = [(r, s, clean(r, s)) for r, s in tr]; kept = [(r, s, t) for r, s, t in cl if t]
print(f"   after removing the heading lines and CJK texts: trainable steps with text {len(kept)} of {len(tr)} = {pct(len(kept), len(tr))} (before cleaning {len(tr_t)}); emptied by the cleaning {len(tr_t) - len(kept)}")
print("      by tool: " + ", ".join(f"{t} {c}" for t, c in collections.Counter(s["tool"] for r, s, t in kept).most_common()))
KL = [len(t) for r, s, t in kept]
print(f"      text length: median {q(KL, .5)}, p75 {q(KL, .75)}, p90 {q(KL, .9)}, mean {st.mean(KL):.0f}, total {sum(KL)} characters; first step median {q([len(t) for r, s, t in kept if s['k'] == 0], .5)}")
ep = collections.Counter(r["id"] for r, s, t in kept); v = sorted(ep.values())
print(f"      trained steps per episode: min {v[0]}, median {q(v, .5)}, max {v[-1]}; episodes with none {len(rows) - len(ep)}")
add = sum(KL) / cpt; w = W["B"] * scale * (1 + add / teach_tok); tot = w + 2736
print(f"      size: teacher windows about {w:.0f}, with native x2 {tot:.0f} windows per epoch, 2 epochs {tot * 2.801 / 3600:.2f} h + 0.5 h = {tot * 2.801 / 3600 + 0.5:.2f} h")
