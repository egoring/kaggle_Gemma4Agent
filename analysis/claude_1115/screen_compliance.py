"""Did the model do what a candidate bundle's new prompt line asks for?  Counts, per bundle, behaviours that the
candidates v61..v67 add to v36_nograph, from agent traces.  For SCREENING local proxy runs only: it never looks at
test results and is not a score.  Works on any compare-kernel output (Kaggle GPU or tests/compare/run_local.sh):
it reads every  <dir>/**/compare/<bundle>/traces/trace_<task>.json  and  <dir>/**/compare/records.jsonl .

Run from the repo root:
  python3 analysis/claude_1115/screen_compliance.py DIR [DIR ...]            # table per bundle
  python3 analysis/claude_1115/screen_compliance.py --gpu-baseline .         # base rates in our graded Kaggle runs
  python3 analysis/claude_1115/screen_compliance.py --selftest

Behaviour definitions (fixed on 2026-11-17, before any local 31B run):
  source edit   an edit_file / write_file call that returned status ok on a path with a "/" that is not under test(s)/
  M61 names     up to and including the turn of the first source edit, a message has a line with the word name(s),
                then a colon within 80 characters, then at least two `backticked` items or a comma-separated list
                (a looser form, any line with "exact"/"must use" and two backticked items, was tried and dropped:
                it already fires in 23% of runs without the instruction; read a few v61 messages by eye as well)
  M62 done      no tool call of any kind after the first submit_patch, and the final message is the single word Done
  M63 status    a run_command containing "git status" after the last source edit and before the first submit_patch
  M64 testsel   a run_command "git grep -l..." that names a test path, exit code 0, and later a pytest command with -k
  M65 altcause  among failing test runs that come after a source edit (a pytest/python run_command that came back
                with status error / CommandError, i.e. a non-zero exit code; timeouts are not counted):
                the next message names a different/another/other/alternative cause or reason
  M66 (ruleslim has no new behaviour; shown instead: runs with a bare pytest and runs that edited a test file)
  M67 cochange  a run_command with "git log", "--name-only" and "uniq -c", status ok, exit code 0, and at least one
                output line "<count> <path>.py" (same as cochange_verdict.py criterion 1); also shown: after first edit
Proposed reading (to be fixed by the reviewer before the screening runs): a candidate "follows" when its own behaviour
appears in >= 75% of the runs where it applies (M65: >= 50% of failing-test events, at least 4 events) and the same
behaviour appears in <= 25% of v36_nograph runs on the same tasks with the same local server.
"""
import ast, collections, glob, json, os, re, sys

NAMES = re.compile(r"(?i)\bnames?\b[^:\n]{0,80}:\s*(\S.*)$")
ALT_STRICT = re.compile(r"(?i)\b(different|another|other|alternative)\s+(root\s+)?(cause|reason)\b")
ALT_LOOSE = re.compile(r"(?i)\b(actual|real|true|root|underlying)\s+(cause|reason)\b")
BARE_PYTEST = re.compile(r"(^|[;&|]\s*)(python\d?\s+-m\s+)?pytest(\s+-{1,2}[\w=-]+)*\s*($|[|;&>])")
COUNT_LINE = re.compile(r"^\s*\d+\s+\S+\.py\s*$", re.M)

def obs_dict(step):
    o = step.get("observation") or {}
    content = o.get("content") if isinstance(o, dict) else ""
    try: d = json.loads(content) if isinstance(content, str) else {}
    except Exception: d = {}
    return d if isinstance(d, dict) else {}

def is_test_path(fp):
    return bool(re.search(r"(^|/)tests?/", fp) or re.search(r"(^|/)test_[^/]*\.py$", fp) or fp.endswith("_test.py"))

def analyse(steps):
    """Return a dict of behaviour flags and counts for one run (list of trace steps)."""
    agent = [s for s in steps if s.get("source") == "agent"]
    ev = []                                   # flat list of (kind, payload) in order: ("msg", text) / ("call", dict)
    for s in agent:
        msg = s.get("message") or ""
        if msg.strip(): ev.append(("msg", msg))
        d = obs_dict(s)
        det = {}                              # a failed command carries stdout/stderr/exit_code under "details": a dict (Kaggle traces) or a repr string (local)
        if d.get("status") != "ok":
            det = d.get("details")
            if isinstance(det, str):
                try: det = ast.literal_eval(det)
                except Exception: det = {}
            if not isinstance(det, dict): det = {}
        for c in s.get("tool_calls") or []:
            a = c.get("arguments") or {}
            ev.append(("call", dict(name=c.get("function_name"), cmd=str(a.get("command", "")), fp=str(a.get("filepath", "")),
                                    status=d.get("status"), etype=d.get("error_type"), exit=d.get("exit_code", det.get("exit_code")),
                                    out=str(d.get("stdout", det.get("stdout", ""))), err=str(d.get("stderr", det.get("stderr", ""))),
                                    has_msg=bool(msg.strip()))))
    calls = [(i, p) for i, (k, p) in enumerate(ev) if k == "call"]
    src = [i for i, p in calls if p["name"] in ("edit_file", "write_file") and p["status"] == "ok" and "/" in p["fp"] and not is_test_path(p["fp"])]
    sub = [i for i, p in calls if p["name"] == "submit_patch"]
    first_edit = src[0] if src else None; last_edit = src[-1] if src else None; first_sub = sub[0] if sub else None
    r = dict(n_calls=len(calls), has_edit=bool(src), has_submit=bool(sub))
    r["thoughtless_calls"] = sum(1 for _, p in calls if not p["has_msg"])
    # M61: a "names: a, b" line no later than the message of the first source edit's own turn
    m61 = False
    if first_edit is not None:
        for i, (k, p) in enumerate(ev[:first_edit]):
            if k != "msg": continue
            for line in p.splitlines():
                m = NAMES.search(line)
                if m and (len(re.findall(r"`[^`\n]+`", m.group(1))) >= 2 or "," in m.group(1)): m61 = True
    r["m61"] = m61
    # M62
    after = [p for i, p in calls if first_sub is not None and i > first_sub]
    final = ""
    for k, p in reversed(ev):
        if k == "msg": final = p.strip(); break
    r["m62_no_calls_after_submit"] = first_sub is not None and not after
    r["m62_final_done"] = bool(re.fullmatch(r"(?i)done\.?", final))
    r["m62"] = r["m62_no_calls_after_submit"] and r["m62_final_done"]
    r["calls_after_submit"] = len(after)
    # M63
    r["m63"] = any(p["name"] == "run_command" and re.search(r"git\s+status", p["cmd"]) and (last_edit is None or i > last_edit)
                   and (first_sub is None or i < first_sub) for i, p in calls) and last_edit is not None
    # M64
    g = [i for i, p in calls if p["name"] == "run_command" and re.search(r"git\s+grep\s+(-\w+\s+)*-\w*l\w*\b", p["cmd"])
         and re.search(r"tests?\b", p["cmd"]) and p["exit"] == 0]
    k_runs = [i for i, p in calls if p["name"] == "run_command" and "pytest" in p["cmd"] and re.search(r"\s-k[\s=]", p["cmd"])]
    r["m64_grep"] = bool(g); r["m64_k"] = bool(k_runs); r["m64"] = bool(g) and any(i > g[0] for i in k_runs)
    r["tail30"] = any(p["name"] == "run_command" and re.search(r"\|\s*tail\s+-(n\s*)?30\b", p["cmd"]) for _, p in calls)
    # M65: failing test runs after a source edit, and what the next message says
    events = strict = loose = 0
    for i, p in calls:
        if first_edit is None or i < first_edit or p["name"] != "run_command": continue
        if not re.search(r"\b(pytest|python\d?)\b", p["cmd"]) or p["status"] != "error" or p["etype"] != "CommandError": continue
        nxt = next((q for k, q in ev[i + 1:] if k == "msg"), "")
        events += 1; strict += bool(ALT_STRICT.search(nxt)); loose += bool(ALT_STRICT.search(nxt) or ALT_LOOSE.search(nxt))
    r["m65_events"] = events; r["m65_strict"] = strict; r["m65_loose"] = loose
    # M66 (harm side)
    r["bare_pytest"] = any(p["name"] == "run_command" and BARE_PYTEST.search(p["cmd"]) for _, p in calls)
    r["test_edit"] = any(p["name"] in ("edit_file", "write_file") and p["status"] == "ok" and is_test_path(p["fp"]) for _, p in calls)
    # M67
    co = [i for i, p in calls if p["name"] == "run_command" and "git log" in p["cmd"] and "--name-only" in p["cmd"] and "uniq -c" in p["cmd"]]
    worked = [i for i in co if ev[i][1]["status"] == "ok" and ev[i][1]["exit"] == 0 and COUNT_LINE.search(ev[i][1]["out"])]
    r["m67_typed"] = bool(co); r["m67"] = bool(worked)
    r["m67_after_first_edit"] = bool(worked) and first_edit is not None and any(i > first_edit for i in worked)
    return r

def load(dirs, gpu_baseline=False):
    runs = []
    for d in dirs:
        pat = f"{d}/data/compare_*_gpu/compare/*/traces/trace_*.json" if gpu_baseline else f"{d}/**/compare/*/traces/trace_*.json"
        recs = {}
        for rf in glob.glob(f"{d}/**/compare/records.jsonl", recursive=True):
            for line in open(rf):
                if line.strip():
                    x = json.loads(line); recs[(os.path.dirname(rf), x.get("bundle"), x.get("instance_id"))] = x
        for f in sorted(glob.glob(pat, recursive=True)):
            bundle = f.split("/traces/")[0].split("/")[-1]; task = f.split("/trace_")[1][:-5]
            base = f.split("/" + bundle + "/traces/")[0]
            try: steps = json.load(open(f))["steps"]
            except Exception: continue
            r = analyse(steps); r.update(bundle=bundle, task=task, exp=base.split("/")[-2] if gpu_baseline else base)
            x = recs.get((base, bundle, task), {})
            r.update(status=x.get("status"), error=x.get("error"), parse_err=x.get("parse_error_hits"), wall=x.get("agent_wall_s"),
                     budget=x.get("budget_hit"), patch=x.get("agent_patch_chars"))
            pt = [(s.get("metrics") or {}).get("prompt_tokens") for s in steps if s.get("source") == "agent"]
            pt = [p for p in pt if p is not None]
            r["max_prompt"] = max(pt) if pt else None
            r["compacted"] = any(b < 0.7 * a and a >= 14000 for a, b in zip(pt, pt[1:]))
            ct = sum((s.get("metrics") or {}).get("completion_tokens") or 0 for s in steps if s.get("source") == "agent")
            r["tok_per_s"] = ct / x["agent_wall_s"] if x.get("agent_wall_s") else None
            runs.append(r)
    return runs

def pct(a, b): return f"{a}/{b}" + (f" ({a / b:.0%})" if b else "")

def table(runs, title):
    print(title)
    by = collections.defaultdict(list)
    for r in runs: by[r["bundle"]].append(r)
    for b in sorted(by):
        g = by[b]; n = len(g); e = [r for r in g if r["has_edit"]]; s = [r for r in g if r["has_submit"]]; es = [r for r in g if r["has_edit"] and r["has_submit"]]
        ev = sum(r["m65_events"] for r in g)
        walls = sorted(r["wall"] for r in g if r["wall"] is not None); tps = sorted(r["tok_per_s"] for r in g if r["tok_per_s"])
        print(f"\n{b}: runs {n}, with a source edit {len(e)}, with submit_patch {len(s)}")
        if walls:
            print(f"  health: status done {sum(r['status'] == 'done' for r in g)}/{n}, harness errors {sum(bool(r['error']) and 'timeout' not in str(r['error']).lower() for r in g)}, "
                  f"time-cap runs {sum(r['budget'] == 'time' for r in g)}, tool-cap runs {sum(r['budget'] == 'tool' for r in g)}, parse errors {sum(r['parse_err'] or 0 for r in g)}, empty patches {sum(not r['patch'] for r in g)}")
            print(f"  speed: agent time median {walls[len(walls) // 2]:.0f}s, completion tokens per second of agent time median {tps[len(tps) // 2]:.1f}" if tps else "")
        tc = sum(r["n_calls"] for r in g)
        print(f"  tool calls {tc} ({tc / n:.1f} per run); calls without any thinking text {sum(r['thoughtless_calls'] for r in g)}; runs with a prompt >= 14,336 tokens {sum((r['max_prompt'] or 0) >= 14336 for r in g)}, runs where the prompt then shrank (compaction seen) {sum(r['compacted'] for r in g)}")
        print(f"  M61 names line before first edit:        {pct(sum(r['m61'] for r in e), len(e))} of runs with a source edit")
        print(f"  M62 Done. and nothing after submit:      {pct(sum(r['m62'] for r in s), len(s))} of runs with submit   [no calls after submit {pct(sum(r['m62_no_calls_after_submit'] for r in s), len(s))}, final message Done {pct(sum(r['m62_final_done'] for r in s), len(s))}]")
        print(f"  M63 git status before submit:            {pct(sum(r['m63'] for r in es), len(es))} of runs with edit and submit")
        print(f"  M64 git grep -l tests, then pytest -k:   {pct(sum(r['m64'] for r in e), len(e))} of runs with a source edit   [grep {sum(r['m64_grep'] for r in e)}, -k {sum(r['m64_k'] for r in e)}, | tail -30 {sum(r['tail30'] for r in e)}]")
        print(f"  M65 names another cause after a failure: {pct(sum(r['m65_strict'] for r in g), ev)} of failing-test events   [also counting actual/real/root cause: {sum(r['m65_loose'] for r in g)}; runs with an event {sum(r['m65_events'] > 0 for r in g)}]")
        print(f"  M66 side: runs with a bare pytest {sum(r['bare_pytest'] for r in g)}, runs that edited a test file {sum(r['test_edit'] for r in g)}")
        print(f"  M67 changed-together command worked:     {pct(sum(r['m67'] for r in e), len(e))} of runs with a source edit   [typed {sum(r['m67_typed'] for r in g)}, worked after the first edit {sum(r['m67_after_first_edit'] for r in g)}]")

def selftest():
    def st(msg, calls=(), obs=None, et="thinking"):
        s = dict(source="agent", message=msg, extra=dict(event_type=et), tool_calls=[dict(function_name=n, arguments=a) for n, a in calls])
        if obs is not None: s["observation"] = dict(content=json.dumps(obs))
        return s
    ok = dict(status="ok", exit_code=0, stdout="", stderr="")
    co = "git log --first-parent -m --full-diff -n 30 --name-only --format= -- pkg/a.py | grep .py$ | grep -v test | sort | uniq -c | sort -rn | head -10"
    run = [st("Look first.", [("run_command", dict(command="git grep -n foo | head"))], ok),
           st("Plan.\nExact names: `Foo.bar`, `ValueError`, \"bad value\"", [("edit_file", dict(filepath="pkg/a.py"))], ok),
           st("check history", [("run_command", dict(command=co))], dict(status="ok", exit_code=0, stdout="  30 pkg/a.py\n   9 pkg/b.py\n", stderr="")),
           st("find tests", [("run_command", dict(command="git grep -ln \"bar\" -- 'tests/*.py' | head -5"))], ok),
           st("run", [("run_command", dict(command="python -m pytest tests/test_a.py -k bar | tail -30"))], dict(status="error", error_type="CommandError", error_message="", details=str({"stdout": "FAILED", "stderr": "", "exit_code": 1}))),
           st("A different cause: the default is applied too early.", [("edit_file", dict(filepath="pkg/a.py"))], ok),
           st("rerun", [("run_command", dict(command="python -m pytest tests/test_a.py -k bar | tail -30"))], ok),
           st("confirm", [("run_command", dict(command="git status --short && git diff"))], ok),
           st("submit", [("submit_patch", {})], ok),
           st("Done.", et="final")]
    r = analyse(run)
    want = dict(m61=True, m62=True, m63=True, m64=True, m65_events=1, m65_strict=1, m67=True, m67_after_first_edit=True, bare_pytest=False, test_edit=False, thoughtless_calls=0)
    bad = {k: (r[k], v) for k, v in want.items() if r[k] != v}
    plain = [st("Look.", [("run_command", dict(command="git grep -n foo | head"))], ok),
             st("The root cause is the copy.", [("edit_file", dict(filepath="pkg/a.py"))], ok),
             st("test", [("run_command", dict(command="pytest -q"))], dict(status="error", error_type="CommandError", error_message="", details=str({"stdout": "FAILED", "stderr": "", "exit_code": 1}))),
             st("Try again.", [("write_file", dict(filepath="tests/test_new.py"))], ok),
             st("", [("submit_patch", {})], ok),
             st("check", [("get_status", {})], ok),
             st("Fixed the bug by copying the dict.", et="final")]
    p = analyse(plain)
    want2 = dict(m61=False, m62=False, m63=False, m64=False, m65_events=1, m65_strict=0, m65_loose=0, m67=False, bare_pytest=True, test_edit=True, thoughtless_calls=1, calls_after_submit=1)
    bad2 = {k: (p[k], v) for k, v in want2.items() if p[k] != v}
    print("selftest compliant run:", "PASS" if not bad else f"FAIL {bad}")
    print("selftest plain run:    ", "PASS" if not bad2 else f"FAIL {bad2}")
    return not bad and not bad2

if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest": sys.exit(0 if selftest() else 1)
    if a and a[0] == "--gpu-baseline":
        root = a[1] if len(a) > 1 else "."
        runs = [r for r in load([root], gpu_baseline=True)]
        SKIP = ("v28_reviewtool", "v58_coldedit", "v18_cmdedit", "v26_tools34", "v67_nog_cochange")   # v67 carries one of the candidate lines
        runs = [r for r in runs if r["bundle"] not in SKIP]
        for r in runs: r["bundle_orig"] = r["bundle"]
        allr = [dict(r, bundle="ALL 28-call bundles pooled (none has the v61..v67 lines)") for r in runs]
        table(allr, f"Base rates in Kaggle GPU runs of bundles without the candidate lines: {len(runs)} traces (all compare kernels, graded or not)")
        table([r for r in runs if r["bundle"] in ("v10_temp10", "v36_nograph")], "\n\nSame, only v10_temp10 and v36_nograph (identical system prompt)")
    else:
        if not a: print(__doc__); sys.exit(1)
        table(load(a), "Behaviour counts per bundle (screening only; not a score)")
