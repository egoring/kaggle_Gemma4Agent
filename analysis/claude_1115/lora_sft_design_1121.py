"""Numbers behind the LoRA v5 design note (claude/gemma4-dev-agent-lora-sft-design-1121.md).  Written 2026-11-21.
Read-only.  Counts, seconds and task ids only; no patch bodies, no problem text.
Run from the repo root (the kit files are downloaded data, hence -I):
  python3 -I analysis/claude_1115/lora_sft_design_1121.py . > analysis/claude_1115/lora_sft_design_1121_out.txt

 1  the kit's teacher layer (external B) as published: what is in it and what the kit removed
 2  what LoRA v3 was trained on (data/lora_v3_kit_build/render_8192/train.jsonl)
 3  planned v5 training set: rows, windows, TPU hours
 4  GPU check: task set from the 191 graded 8-minute / 28-call runs, wall time, quota, sharpness of the gates
 5  leaderboard rule for an adapter bundle (same integer-draw model as plan_review_1119.py)
 6  calendar from 2026-11-21 to the deadline
"""
import collections, contextlib, datetime as dt, io, json, math, os, statistics as st, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(ROOT, "data", "lora_v3_kit")
def Phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
def pct(a, b): return f"{100.0 * a / b:.1f}%" if b else "-"

# ---------------------------------------------------------------- 1
print("1) kit external B (teacher: Qwen3-Coder-480B through OpenHands, converted by the kit author)")
rows = []
for part in range(4):
    with open(os.path.join(KIT, f"lora_external_B.part{part:03d}.jsonl"), "rb") as f:
        for line in f:
            d = json.loads(line); ex = d["sft_examples"]; pl = d.get("planning_calls_dropped") or {}
            rows.append(dict(
                inst=d["instance"], repo=d["repo"].lower(), calls=d["tool_calls"], steps=len(ex), budget=d.get("budget"),
                prose=d.get("source_visible_prose_characters_omitted", 0), think=pl.get("think", 0), tracker=pl.get("task_tracker", 0),
                empty=sum(1 for e in ex if e["completion"].startswith("<channel|>") or e["completion"].startswith("<|channel>thought\n<channel|>")),
                runcmd=sum(1 for e in ex if "<|tool_call>call:run_command{" in e["completion"]),
                wrapped=sum(1 for e in ex if "<|tool_call>call:run_command{" in e["completion"] and "__public_sft_output=" in e["completion"]),
                tgt=sum(e["completion_tokens"] for e in ex), has_reason=sum(1 for m in d["messages"] if m["role"] == "assistant" and ((m.get("reasoning_content") or "").strip() or (m.get("content") or "").strip())),
                id_ok=str(d.get("id", "")).startswith("chatcmpl-"), row_sha=bool(d.get("source_row_sha256")), src=(d.get("source"), d.get("source_revision"), d.get("license")),
                model=d.get("generating_model"), replay=d.get("observations_replayed")))
            del d
nB = len(rows); steps = sum(r["steps"] for r in rows)
print(f"   episodes {nB} on {len({r['inst'] for r in rows})} tasks in {len({r['repo'] for r in rows})} repositories; assistant steps {steps}; target tokens {sum(r['tgt'] for r in rows)}")
print(f"   generating model {dict(collections.Counter(r['model'] for r in rows))}")
print(f"   source {dict(collections.Counter(r['src'] for r in rows))}")
print(f"   rows that carry a source id (chatcmpl-...) {sum(r['id_ok'] for r in rows)}/{nB}, a source row hash {sum(r['row_sha'] for r in rows)}/{nB}; observations replayed by the kit: {dict(collections.Counter(r['replay'] for r in rows))}")
print(f"   budget label in the kit {dict(collections.Counter(r['budget'] for r in rows))}; budget-counted calls per episode min {min(r['calls'] for r in rows)}, median {st.median(r['calls'] for r in rows):.0f}, max {max(r['calls'] for r in rows)}; episodes with <= 28 calls {sum(r['calls'] <= 28 for r in rows)}")
print(f"   steps whose thought is empty {sum(r['empty'] for r in rows)}/{steps}; assistant messages with any text or reasoning {sum(r['has_reason'] for r in rows)}")
pr = sorted(r["prose"] for r in rows)
print(f"   teacher prose the kit left out: {sum(pr)} characters in {sum(1 for x in pr if x > 0)}/{nB} episodes; per episode p10 {pr[nB // 10]}, median {pr[nB // 2]}, p90 {pr[nB * 9 // 10]}; per step {sum(pr) / steps:.1f} characters")
pps = sorted(r["prose"] / r["steps"] for r in rows)
print(f"      per-episode mean characters per step: p10 {pps[nB // 10]:.0f}, median {pps[nB // 2]:.0f}, p90 {pps[nB * 9 // 10]:.0f}; episodes below 100 per step: {sum(1 for x in pps if x < 100)}")
print(f"   planning calls the kit left out: think {sum(r['think'] for r in rows)} (in {sum(1 for r in rows if r['think'])}/{nB} episodes), task tracker {sum(r['tracker'] for r in rows)}")
print(f"   run_command steps {sum(r['runcmd'] for r in rows)}, of which wrapped in the kit's __public_sft_output shell wrapper {sum(r['wrapped'] for r in rows)} ({pct(sum(r['wrapped'] for r in rows), sum(r['runcmd'] for r in rows))})")
print(f"   rows in repositories whose name contains httpx: {sum('httpx' in r['repo'] for r in rows)}")

# ---------------------------------------------------------------- 2
print("\n2) what LoRA v3 was trained on (render_8192/train.jsonl; segments are [text, loss flag])")
tier = {}; repo_of = {}
for line in open(os.path.join(ROOT, "analysis", "lora_v3_kit", "instances_train.txt")):
    p = line.rstrip("\n").split("\t")
    if len(p) >= 3: tier[p[0]] = p[1]; repo_of[p[0]] = p[2].lower()
rep = json.load(open(os.path.join(ROOT, "analysis", "lora_v3_kit", "build_report.json")))
W = collections.Counter(); CH = collections.Counter(); L1 = collections.Counter(); wrap_loss = wrap_ctx = wrap_win = 0; thought_loss = 0
head28 = collections.Counter(); head40 = collections.Counter(); warn40 = collections.Counter(); warn28 = collections.Counter(); TRJ = collections.defaultdict(set)
with open(os.path.join(ROOT, "data", "lora_v3_kit_build", "render_8192", "train.jsonl"), "rb") as f:
    for line in f:
        d = json.loads(line); t = tier.get(d["instance_id"]) or tier.get(d["instance_id"].split("#")[0], "?"); W[t] += 1; hit = False; TRJ[t].add(d["instance_id"])
        h0 = d["segments"][0][0]; head28[t] += "Tool calls allowance: 28 calls" in h0; head40[t] += "Tool calls allowance: 40 calls" in h0
        whole = "".join(x[0] for x in d["segments"]); warn40[t] += whole.count("/40 used)"); warn28[t] += whole.count("/28 used)")
        for text, flag in d["segments"]:
            CH[t] += len(text); c = text.count("__public_sft_output=")
            if flag:
                L1[t] += 1; wrap_loss += 1 if c else 0; hit = hit or c > 0
                if "<|channel>thought" in text: thought_loss += 1
            else: wrap_ctx += c
        wrap_win += hit
nW = sum(W.values()); tok = rep["train"]["stats_train"]["tokens"]; cpt = sum(CH.values()) / tok
nBtr = len(TRJ["B"])
print(f"   selected episodes by tier {dict(collections.Counter(tier.values()))}; episodes in the training file {dict((k, len(v)) for k, v in TRJ.items())} (the other {len(tier) - sum(len(v) for v in TRJ.values())} selected ones are the validation split)")
print(f"   windows {nW} = {dict(W)}; trained (loss-1) segments {sum(L1.values())} = {dict(L1)}")
print(f"   loss-1 segments that contain a thought channel: {thought_loss}  (v3 put loss on the tool call only)")
print(f"   loss-1 segments that contain the kit's shell wrapper: {wrap_loss}/{sum(L1.values())} ({pct(wrap_loss, sum(L1.values()))}), in {wrap_win}/{nW} windows; wrapper occurrences in context segments {wrap_ctx}")
print(f"   budget text: windows whose first user message says 28 calls {dict(head28)}, says 40 calls {dict(head40)}; budget warnings counted against 40 {dict(warn40)}, against 28 {dict(warn28)}")
print(f"   tokens {tok} (build report), characters {sum(CH.values())} -> {cpt:.2f} characters per token in this corpus; loss-1 tokens {rep['train']['stats_train']['loss1_tokens']}")
print(f"   exclusions recorded by the v3 build: httpx {rep['excluded_httpx']['n']}, rows in the 50 evaluation repositories {rep['excluded_eval_repo_rows']['n']} (+ the 50 evaluation rows themselves), over the 40-call cap {rep['excluded_over_cap']['n']}; with a 28-call cap {rep['b_after_httpx_le28']} rows would have been left")

# ---------------------------------------------------------------- 3
print("\n3) planned v5 training set")
VAL_REPOS = ("asfhyp3/hyp3-sdk", "astanin/python-tabulate", "codesankalp/dsalgo", "pre-commit/pre-commit-hooks", "tern-tools/tern", "ucfopen/canvasapi")
b_train = [i for i, t in tier.items() if t == "B"]
in_val = [i for i in b_train if repo_of[i] in VAL_REPOS]
keep = set(b_train) - set(in_val)
by_inst = {r["inst"]: r for r in rows}
sel = [by_inst[i] for i in keep if i in by_inst]
print(f"   v3's teacher rows {len(b_train)}; in the six native validation repositories {len(in_val)} -> candidates {len(keep)} (found in the kit files {len(sel)})")
sel_steps = sum(r["steps"] for r in sel); sel_prose = sum(r["prose"] for r in sel)
print(f"   candidates: steps {sel_steps}, prose to restore {sel_prose} characters ({sel_prose / sel_steps:.0f} per step) ~ {sel_prose / cpt / 1e6:.2f} M tokens at {cpt:.2f} characters per token; think calls to fold in {sum(r['think'] for r in sel)}")
print(f"   candidates by call count: <= 28: {sum(r['calls'] <= 28 for r in sel)}, 29-34: {sum(29 <= r['calls'] <= 34 for r in sel)}, 35-40: {sum(r['calls'] >= 35 for r in sel)}")
teach_tok = tok * CH["B"] / sum(CH.values()); add = sel_prose / cpt; scale = len(sel) / nBtr
w_teacher = W["B"] * scale * (1 + add / (teach_tok * scale))
NATIVE_W, STEP_S, EPOCHS, OVERHEAD_H = 1368, 2.801, 2, 0.5
print(f"   teacher windows: v3 had {W['B']} for {nBtr} training episodes; for {len(sel)} with the restored thoughts about {w_teacher:.0f} (token count up {100 * add / (teach_tok * scale):.1f}%)")
for native_rep in (1, 2):
    w = w_teacher + NATIVE_W * native_rep; steps_e = w / 2; h = steps_e * EPOCHS * STEP_S / 3600
    print(f"   native windows x{native_rep} ({NATIVE_W * native_rep}): {w:.0f} windows per epoch, {steps_e * EPOCHS:.0f} steps for {EPOCHS} epochs, {h:.2f} h at {STEP_S} s per step + {OVERHEAD_H} h = {h + OVERHEAD_H:.2f} h (guard 8.5 h, weekly TPU quota 30 h)")
tpw = tok / nW; seen = (w_teacher + NATIVE_W * 2) * tpw * EPOCHS
print(f"   tokens read in training (x2 native plan): {seen / 1e6:.0f} M at {tpw:.0f} tokens per window; the published full fine-tune on the same source read 8.9 B (30B model) -> {8.9e9 / seen:.0f} times more")
print(f"   reference: v3 {rep['train']['windows_train']} windows x 2 epochs = 3.36 h of training in a 4.30 h session; v4 1368 windows x 2 = 82.2 minutes in all")

# ---------------------------------------------------------------- 4
print("\n4) GPU check")
src = open(os.path.join(HERE, "budget_relief_model.py")).read(); marker = "\nCONFIGS = "; assert marker in src
B = {"__name__": "brm"}; old = sys.argv; sys.argv = ["brm", ROOT]
try:
    with contextlib.redirect_stdout(io.StringIO()): exec(compile(src.split(marker)[0], "budget_relief_model.py", "exec"), B)
finally: sys.argv = old
R = B["rows"]; cls = B["cls"]
bt = collections.defaultdict(list)
for r in R: bt[r["task"]].append(r)
for c in ("always", "sometimes"):
    ts = sorted(t for t in bt if cls[t] == c)
    print(f"   {c}-solved tasks {len(ts)}: " + ", ".join(f"{t} {sum(x['ok'] for x in bt[t])}/{len(bt[t])} {st.mean(x['wall'] for x in bt[t]):.0f}s" for t in ts))
A = sorted(t for t in bt if cls[t] == "always"); S_ = sorted(t for t in bt if cls[t] == "sometimes")
wall = sum(st.mean(x["wall"] for x in bt[t]) for t in A + S_)
RUN_H = (2.90 + 1.78) / (26 + 16)
n_runs = 2 * len(A + S_)
print(f"   check set = always + sometimes = {len(A + S_)} tasks, two arms = {n_runs} runs; agent time per arm about {wall / 60:.0f} minutes without an adapter")
print(f"   wall per run in the last two GPU kernels: (2.90 h + 1.78 h) / (26 + 16 runs) = {RUN_H * 60:.1f} minutes -> {n_runs} runs about {n_runs * RUN_H:.1f} h, + offline gates and a second server start about 0.6 h = {n_runs * RUN_H + 0.6:.1f} h wall, quota x2 = {2 * (n_runs * RUN_H + 0.6):.1f} h")
print(f"   quota: 30 h a week; since the 11/21 reset about 5.8 + 3.6 = 9.4 h used (team estimate), 3.7 h more if compare_v75sib runs; the next reset is 11/28 09:00 KST")
na = len(A)
def binom_ge(n, k, p): return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))
print(f"   SAFE gate (adapter arm solves at least {na - 1} of the {na} always-solved tasks): pass probability if each of them is still solved with probability")
print("      " + ", ".join(f"{q:.2f}: {100 * binom_ge(na, na - 1, q):.0f}%" for q in (0.99, 0.95, 0.90, 0.80, 0.70)))
v4r = (1.22, 0.93, 0.744, 2.022, 1.282, 1.417); sdlog = st.stdev(math.log(x) for x in v4r); se = sdlog / math.sqrt(len(A + S_))
print(f"   TIME gate (mean agent time ratio <= 1.10): spread of the six per-task ratios of the v4 check, SD of log ratio {sdlog:.2f} -> rough SE on {len(A + S_)} tasks {se:.3f}")
print("      pass probability if the true ratio is " + ", ".join(f"{m}: {100 * Phi((math.log(1.10) - math.log(m)) / se):.0f}%" for m in (1.00, 1.05, 1.085, 1.12, 1.18, 1.25)) + "   (rough; 1.085 = run-level cost of an adapter that changes nothing)")

# ---------------------------------------------------------------- 5
print("\n5) leaderboard rule for the adapter bundle: draw 1 >= 11 -> draw 2; pass if draw 1 + draw 2 >= 22")
MU0, SD0 = 9.56, 0.73
def pmf(mu, sd):
    sd = math.sqrt(sd * sd - 1.0 / 12.0)
    p = {k: Phi((k + 0.5 - mu) / sd) - Phi((k - 0.5 - mu) / sd) for k in range(0, 30)}
    t = sum(p.values()); return {k: v / t for k, v in p.items() if v > 1e-15}
print(f"   family without an adapter: mean {MU0}, SD {SD0} per draw (16 draws); d = true change in tasks out of 58")
print("   d        P(draw 1 >= 11)   P(pass)   slots used on average")
for d in (-1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0):
    p = pmf(MU0 + d, SD0); p1 = sum(v for k, v in p.items() if k >= 11)
    pp = sum(v1 * v2 for k1, v1 in p.items() if k1 >= 11 for k2, v2 in p.items() if k1 + k2 >= 22)
    print(f"   {d:+.1f}     {100 * p1:6.1f}%          {100 * pp:5.1f}%    {1 + p1:.2f}")
grid = [x / 20 for x in range(-80, 81)]
def rule_p(d):
    p = pmf(MU0 + d, SD0); p1 = sum(v for k, v in p.items() if k >= 11)
    return p1, sum(v1 * v2 for k1, v1 in p.items() if k1 >= 11 for k2, v2 in p.items() if k1 + k2 >= 22)
print("   the same two probabilities averaged over what d could be (a judgement about d, not a measurement)")
for name, m_, s_ in (("d ~ N(-0.5, 1.0): the public record, no adapter above its own baseline", -0.5, 1.0), ("d ~ N(0.0, 1.0): as likely to help as to hurt", 0.0, 1.0), ("d ~ N(-1.0, 1.0)", -1.0, 1.0)):
    w = [math.exp(-0.5 * ((d - m_) / s_) ** 2) for d in grid]; z = sum(w); a = b = 0.0
    for d, x in zip(grid, w):
        p1, pp = rule_p(d); a += x / z * p1; b += x / z * pp
    print(f"      {name}: P(draw 1 >= 11) {100 * a:.1f}%, P(pass) {100 * b:.1f}%, P(d >= +1) {100 * sum(x for d, x in zip(grid, w) if d >= 1.0) / z:.1f}%")
def post(x1, x2, prior):
    w = []
    for d in grid:
        p = pmf(MU0 + d, SD0); w.append(prior(d) * p.get(x1, 0.0) * p.get(x2, 0.0))
    s = sum(w); w = [x / s for x in w]
    return sum(d * x for d, x in zip(grid, w)), sum(x for d, x in zip(grid, w) if d >= 0.6)
priors = (("sceptical N(-0.5, 1.0)", lambda d: math.exp(-0.5 * ((d + 0.5) / 1.0) ** 2)), ("flat on -4..+4", lambda d: 1.0))
print("   what two draws say about d (posterior mean, and probability that d >= +0.6, the break-even of a late swap in final2_private_1121)")
for name, pr_ in priors:
    print(f"      prior {name}: " + "; ".join(f"{a}+{b}: mean {post(a, b, pr_)[0]:+.2f}, P {100 * post(a, b, pr_)[1]:.0f}%" for a, b in ((11, 10), (11, 11), (12, 10), (11, 12), (12, 12))))

# ---------------------------------------------------------------- 6
print("\n6) calendar (KST).  Deadline 2026-12-03 08:59 (= 12/02 23:59 UTC); one submission a day, the day changes at 09:00; last three scoring waits 23.2, 24.1, 23.5 h")
DEADLINE = dt.datetime(2026, 12, 3, 8, 59); TRAIN_H = 6.1; CHECK_H = 8.0; SCORE_H = 24.1
def next_slot(t):
    s = t.replace(hour=9, minute=30, second=0, microsecond=0)
    return s if t <= s else s + dt.timedelta(days=1)
print(f"   assumed: TPU session {TRAIN_H} h, from adapter to GPU verdict {CHECK_H} h (kernel + review), score {SCORE_H} h after a submission, draw 2 on the first slot after draw 1 is scored")
print("   TPU push          queue    adapter ready      GPU verdict        draw 1           score 1          draw 2           score 2          hours before the deadline")
for push in (dt.datetime(2026, 11, 23, 21), dt.datetime(2026, 11, 24, 21), dt.datetime(2026, 11, 25, 21), dt.datetime(2026, 11, 26, 21)):
    for q in (35.4, 62.1):
        ad = push + dt.timedelta(hours=q + TRAIN_H); ver = ad + dt.timedelta(hours=CHECK_H)
        d1 = next_slot(ver); s1 = d1 + dt.timedelta(hours=SCORE_H); d2 = next_slot(s1); s2 = d2 + dt.timedelta(hours=SCORE_H)
        f = lambda t: t.strftime("%m/%d %H:%M")
        print(f"   {f(push)}     {q:5.1f} h   {f(ad)}       {f(ver)}       {f(d1)}      {f(s1)}      {f(d2)}      {f(s2)}      {(DEADLINE - s2).total_seconds() / 3600:6.1f}")
print("   the notebook-publishing date in the competition metadata is 11/25 23:59 UTC = 11/26 08:59 KST; whether private notebook versions can still be made after it is an open forum question (759388, no answer on 11/21)")
