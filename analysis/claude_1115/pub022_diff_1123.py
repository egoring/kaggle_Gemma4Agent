"""Our bundles against the public notebooks that show 0.22, and what our own leaderboard runs of each difference scored.  Written 2026-11-23.
Run from the repo root:
  python3 -I analysis/claude_1115/pub022_diff_1123.py . <outbox>/gemma4_notion_20261118/subs.csv analysis/claude_1115/publb_counts_20261123.txt > analysis/claude_1115/pub022_diff_1123_out.txt
standard library only.  No team name is printed.

Read on the Kaggle Code tab sorted by public score, 2026-11-23 14:44 KST (rendered text only): four notebooks at 0.22, thirteen at 0.20, none above.
The four are the ones read in full on 11/19 (project doc public-top16-1119); the list shows them as updated 1mo, 15d, 7d and 9d ago, so none changed since.
  1  Budget-Aware Coding Agent v2 (V10)       its four files are byte-identical to submissions/v13_pub022 (work log 10/28: 4 of 4 files)
  2  Version 1 added Adaptor                  Budget-Fit variant prompt + LoRA adapter (rank 16, 52 examples, largest |lora_B| 0.0044), T 0.2, output cap 6144
  3  Repair Lab: Compare Before You Submit    Patchsmith prompt, 6 tools, command limit 60 s, T 0.2
  4  3 tweaks, 40 tool calls, no training     Budget-Fit prompt + 40 tool calls + one-word finish + issue text repeated at the end, T 0.2
Only no. 1 exists in the repo as files.  No. 4 was read again on 11/23 14:50 KST (latest version V3; its 0.22 is from V1): the page's FILES
dict was parsed in the browser and only byte counts and sha256 prefixes (whole files, and each line of the prompt) were taken out; they are
the constants PUB4_FILES and PUB4_LINES below.  Nos. 2 and 3 are described by the settings read on 11/19.
Notebook pages on 11/23: copies 1,263 (no. 1), 163 (no. 2), 251 (no. 3), 153 (no. 4); versions 10, 9, 9 and 3; best score 0.22 at V10, V9, V5 and V1.
Scores: outbox subs.csv (33 submissions up to 11/18) and results/scoring_time.jsonl (the three later ones are named by their submission ids).
"""
import csv, difflib, hashlib, json, math, os, sys
ROOT, SUBS, COUNTS = sys.argv[1], sys.argv[2], sys.argv[3]
S = os.path.join(ROOT, "submissions")
def files(b):
    out = {}
    for d, _, fs in os.walk(os.path.join(S, b)):
        for f in fs:
            p = os.path.join(d, f); out[os.path.relpath(p, os.path.join(S, b))] = open(p, "rb").read()
    return out
def kv(text):                                   # flat reading of the small yaml files: last key on a line -> value
    out = {}
    for line in text.decode().splitlines():
        if ":" in line and not line.strip().startswith("-"):
            k, v = line.split(":", 1)
            if v.strip(): out[k.strip()] = v.strip()
    return out
def tools(text): return [l.strip()[2:] for l in text.decode().splitlines() if l.strip().startswith("- ")]
def tasks(score):
    c = round(float(score) * 100); ks = [k for k in range(59) if math.floor(k * 100 / 58) == c]; assert len(ks) == 1; return ks[0]

print("1) submissions/v13_pub022 (the bytes of public 0.22 notebook no. 1) against our bundles")
pub = files("v13_pub022")
for ours in ("v9_budgetfit", "v10_temp10", "v12_noscratch", "v36_nograph", "v69_nog_time10", "v73_nog_tools40_fx"):
    o = files(ours); assert sorted(o) == sorted(pub)
    diff = [f for f in sorted(pub) if pub[f] != o[f]]; notes = []
    a, b = kv(pub["configs/sampling.yaml"]), kv(o["configs/sampling.yaml"])
    notes += [f"{k} {a[k]} -> {b[k]}" for k in a if a[k] != b[k]]
    a, b = kv(pub["eval_config.yaml"]), kv(o["eval_config.yaml"])
    notes += [f"{k} {a[k]} -> {b[k]}" for k in a if a[k] != b[k]]
    ta, tb = tools(pub["agent.yaml"]), tools(o["agent.yaml"])
    if ta != tb: notes.append(f"tools {len(ta)} -> {len(tb)} (without {', '.join(t for t in ta if t not in tb)})")
    pa, pb = pub["prompts/system.md"].decode(), o["prompts/system.md"].decode()
    la, lb = [x.strip() for x in pa.split("\n") if x.strip()], [x.strip() for x in pb.split("\n") if x.strip()]
    if pa != pb: notes.append(f"prompt {len(pub['prompts/system.md'])} -> {len(o['prompts/system.md'])} bytes, {len(la)} -> {len(lb)} non-empty lines, {len([x for x in lb if x in set(la)])} lines shared word for word")
    print(f"   {ours:20s} files that differ: {', '.join(diff):45s} | " + "; ".join(notes))
k = kv(pub["configs/sampling.yaml"]); e = kv(pub["eval_config.yaml"])
print(f"   v13_pub022 itself: temperature {k['temperature']}, top_p {k['top_p']}, max_output_tokens {k['max_output_tokens']}, thinking_budget {k['thinking_budget']}; "
      f"limits {e['timeout_seconds']} s / {e['max_tool_calls']} calls / {e['max_time_minutes']} min / {e['max_turns']} turns; {len(tools(pub['agent.yaml']))} tools")
shared = {}
for ours in ("v10_temp10",):
    pa, pb = pub["prompts/system.md"].decode(), files(ours)["prompts/system.md"].decode()
    for word in ("28 tool calls", "8 minutes", "12", "20", "docs_src", "patch_size", "search_similar_code", "tests/", "/workspace", "pytest"):
        shared[word] = (word in pa, word in pb)
print("   both prompts carry: " + ", ".join(w for w, (x, y) in shared.items() if x and y) + " (the 28-call / 8-minute budget, an edit by call 12, no new exploration after call 20, the same bans)")

PUB4_FILES = {"agent.yaml": (314, "680799291cc7d156"), "configs/sampling.yaml": (119, "571a934e89911734"), "eval_config.yaml": (94, "e0a9b486990eda91"), "prompts/system.md": (4834, "f69aea8035046d96")}
PUB4_LINES = ("25cf37 e3b0c4 964952 922d11 e3b0c4 713600 e3b0c4 4ab9f7 caacf6 70b5a8 a9fbed fda12b e3b0c4 a71905 811691 c63780 016a5b e3b0c4 a8a0f0 423d7b 662a36 706b69 8143bd afe20c e3b0c4 "
              "720033 331114 b841c7 803dfe fd9e71 e3b0c4 dd5830 9e3302 1f4fa2 0711ed 42dd06 a52653 e3b0c4 cf2d73 8d0371 55016e 1c4d8a 8c5da5 53beb3 7f94e3 9248da 9a1d4d 55bc4c e9f92d e3b0c4").split()
print("\n1b) public 0.22 notebook no. 4 (Budget-Fit + 3 tweaks), by the hashes read from its page")
H = lambda b: hashlib.sha256(b).hexdigest()
bundles = sorted(d for d in os.listdir(S) if os.path.isdir(os.path.join(S, d)) and os.path.exists(os.path.join(S, d, "agent.yaml")))
for f, (size, h) in PUB4_FILES.items():
    same = [b for b in bundles if os.path.exists(os.path.join(S, b, f)) and H(open(os.path.join(S, b, f), "rb").read())[:16] == h]
    show = [b for b in same if b in ("v9_budgetfit", "v10_temp10", "v13_pub022", "v36_nograph", "v72_nog_tools40", "v73_nog_tools40_fx")]
    print(f"   {f:22s} {size:5d} bytes; the same bytes in {len(same)} of our {len(bundles)} bundles" + (f", among them {', '.join(show)}" if show else ""))
for ours in ("v10_temp10", "v73_nog_tools40_fx", "v55_issue_pin"):
    hs = [H(l.encode())[:6] for l in open(os.path.join(S, ours, "prompts", "system.md"), encoding="utf-8").read().split("\n")]
    sm = difflib.SequenceMatcher(a=hs, b=PUB4_LINES, autojunk=False)
    eq = sum(i2 - i1 for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag == "equal" )
    ops = "; ".join(f"{tag} ours {i1 + 1}-{i2} / theirs {j1 + 1}-{j2}" for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")
    print(f"   prompt against {ours:19s} lines the same {eq} of theirs {len(PUB4_LINES)} (ours {len(hs)}); not the same: {ops}")
print("   their lines that our v10 prompt lacks, as read on the page: 30 the finish (one word instead of a short summary); 32-33 the budget heading and sentence with 40 in place of 28;")
print("      37 new, submit at once when a tool reply says the call budget is used up; 47-49 new, a heading, {problem_description} and {hints?}")
print("      unchanged in theirs: at most about 10 calls to find and read, an edit by the 12th call, no new exploration after the 20th")
tj = os.path.join(ROOT, "data", "raw", "tasks.jsonl"); rows = [json.loads(l) for l in open(tj, encoding="utf-8") if l.strip()]
print(f"   hints: {sum(1 for r in rows if (r.get('hints_text') or '').strip())} of the {len(rows)} local tasks carry a non-empty hints_text; the harness already puts hints, when present, into the first user message (agent_runner.py)")

print("\n2) our leaderboard runs of each difference (tasks out of 58)")
score = {}; name = {}
for r in csv.DictReader(open(SUBS, encoding="utf-8-sig")):
    name[r["ref"]] = r["description"].split()[0]
    if r["publicScore"]: score[r["ref"]] = r["publicScore"]
for line in open(os.path.join(ROOT, "results", "scoring_time.jsonl"), encoding="utf-8"):
    if line.strip():
        r = json.loads(line)
        if r.get("status") == "COMPLETE" and r.get("score"): score[r["ref"]] = r["score"]
name.update({"58530977": "v69_nog_time10", "58585979": "v76_nog_time12_fx", "58643310": "v73_nog_tools40_fx"})   # submitted after subs.csv was written
runs = {}
for ref in sorted(score, key=int): runs.setdefault(name[ref], []).append(tasks(score[ref]))
print(f"   scored submissions: {sum(len(v) for v in runs.values())} of {len(name)} (one ended in an error: v11_tool40)")
ROWS = [
    ("no. 1 as it is (its prompt and temperature 0.2)", ["v13_pub022"]),
    ("temperature 0.2 with our prompt (Budget-Fit as published)", ["v9_budgetfit"]),
    ("the same prompt at temperature 1.0 (our final pick no. 1)", ["v10_temp10"]),
    ("no. 1 rule: batch independent searches in one command", ["v32_batch"]),
    ("no. 1 rule: when edit_file fails, fall back to a heredoc edit", ["v14_editfallback", "v18_cmdedit"]),
    ("no. 1 rule: no helper files, reproduce once with python -c", ["v12_noscratch"]),
    ("the two rules above together", ["v60_nog_hygiene"]),
    ("no. 1 rule: after a failed fix try a different cause", ["v65_nog_altcause"]),
    ("nos. 1 and 3: an earlier deadline for the first edit", ["v40_edit9"]),
    ("no. 4: 40 tool calls and a one-word finish", ["v73_nog_tools40_fx"]),
    ("no. 4: issue text repeated at the end of the prompt", ["v55_issue_pin"]),
    ("no. 2: a LoRA adapter (our own, not theirs)", ["v8_lora_c1"]),
    ("public bundle of a 0.24 team as it is (Idris v24)", ["v48_idris24"]),
    ("our 6-tool base and its 10-minute variant", ["v36_nograph", "v69_nog_time10"]),
]
for label, bs in ROWS:
    print(f"   {label:62s} " + ";  ".join(f"{b} {', '.join(map(str, runs[b]))}" for b in bs))
print("   prepared but never submitted: v38/v61 (exact names from the issue first), v41/v63 (git diff before submit), v42/v64 (pick the test with -k), v23/v75 (copy the sibling's pattern)")
allr = [x for v in runs.values() for x in v]
print(f"   all {len(allr)} scored runs: best {max(allr)}, runs with 11: {allr.count(11)}, with 12 or more: {sum(1 for x in allr if x >= 12)}")

print("\n3) the public leaderboard of 11/23 by number of submissions (counts file)")
teams = []                                      # (tasks, submissions) per team
for line in open(COUNTS, encoding="utf-8"):
    if line.startswith("#") or not line.strip(): continue
    s, n, ent, body = [x.strip() for x in line.split("|")]
    for c in body.split():
        e_, cnt = map(int, c.split(":")); teams += [(tasks(s), e_)] * cnt
tot_sub = sum(e_ for _, e_ in teams); top = [(k, e_) for k, e_ in teams if k >= 13]
print(f"   {len(teams)} teams, {tot_sub} submissions ({tot_sub / len(teams):.1f} per team); with 13 tasks or more: {len(top)} teams, {sum(e_ for _, e_ in top)} submissions ({sum(e_ for _, e_ in top) / len(top):.1f} per team)")
print("   submissions   teams   13 or more      12 or more      11 or more      median best   submissions per team   per submission, if every one had the same chance: 13+ / 12+")
for lo, hi in ((1, 1), (2, 2), (3, 4), (5, 9), (10, 19), (20, 29), (30, 99)):
    sel = [(k, e_) for k, e_ in teams if lo <= e_ <= hi]; g = sorted(k for k, _ in sel); n = len(g); m = sum(e_ for _, e_ in sel) / n
    f = lambda t: f"{sum(1 for k in g if k >= t):4d} ({100 * sum(1 for k in g if k >= t) / n:4.1f}%)"
    per = lambda t: 100 * (1 - (1 - sum(1 for k in g if k >= t) / n) ** (1 / m))
    print(f"   {str(lo) if lo == hi else (str(lo) + '-' + str(hi) if hi < 99 else str(lo) + '+'):11s}  {n:5d}   {f(13)}   {f(12)}   {f(11)}   {g[n // 2]:2d}            {m:5.1f}                  {per(13):.2f}% / {per(12):.2f}%")
t13, t12 = sum(1 for k, _ in teams if k >= 13), sum(1 for k, _ in teams if k >= 12)
print(f"   teams that reached 13 or more / all submissions: {t13} / {tot_sub} = {100 * t13 / tot_sub:.2f}%;  12 or more: {t12} / {tot_sub} = {100 * t12 / tot_sub:.2f}%  (a floor for the share of single submissions that scored that high)")
for rate, what in ((1 - (1 - 177 / 346) ** (1 / (sum(e_ for k, e_ in teams if e_ >= 30) / 346)), "12 or more, at the rate of the 30+ group"), (t12 / tot_sub, "12 or more, at the floor rate")):
    print(f"   chance that 35 submissions hold no run with {what} ({100 * rate:.2f}% each): {100 * (1 - rate) ** 35:.0f}%")
ours_n = 35; g = sorted(k for k, e_ in teams if e_ >= 30)
print(f"   our team: {ours_n} submissions, best 11; among the {len(g)} teams with 30 or more submissions {sum(1 for k in g if k >= 12)} have 12 or more and {sum(1 for k in g if k <= 11)} have 11 or fewer")
