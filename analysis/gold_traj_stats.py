"""Summarise results/gold_traj/{full,coder_only}: success/failure counts, tool-call stats, replay checks.

Reads only results/gold_traj/<variant>/summary.json and the per-task records; prints the numbers used in docs/gold_traj.md.
Usage: /opt/anaconda3/bin/python analysis/gold_traj_stats.py
"""
import collections
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2 = set(ROOT.joinpath("data/valset/valset_v2.txt").read_text().split())

for variant in ("full", "coder_only"):
    d = ROOT / "results" / "gold_traj" / variant
    recs = [json.loads(p.read_text()) for p in sorted((d / "_records").glob("*.json"))]
    ok = [r for r in recs if r["resolved"]]
    calls = [r["tool_calls"] for r in ok]
    print(f"== {variant}: tasks={len(recs)} success={len(ok)} fail={len(recs) - len(ok)} v2_in_input={len({r['instance_id'] for r in recs} & V2)}")
    print("  tool calls min/median/max:", min(calls), statistics.median(calls), max(calls), " >12:", sum(c > 12 for c in calls),
          " dist:", dict(sorted(collections.Counter(calls).items())))
    print("  per repo (success/tasks):", {k: f"{sum(r['resolved'] for r in recs if r['repo'].split('/')[-1].lower() == k)}/{sum(1 for r in recs if r['repo'].split('/')[-1].lower() == k)}"
                                          for k in sorted({r['repo'].split('/')[-1].lower() for r in recs})})
    print("  fail reasons:", dict(collections.Counter(r["failure_reason"] for r in recs if not r["resolved"])))
    ident = [r["replay_outputs_identical"] for r in ok]
    full_same = sum(1 for s in ident if s.split("/")[0] == s.split("/")[1])
    print(f"  replay: kept={len(ok)} diff==gold (submit)={len(ok)} replay diff==gold={len(ok)} tool outputs identical on replay: {full_same}/{len(ok)}")
    print("  replay_mismatch / diff_mismatch failures:", sum(1 for r in recs if r.get("failure_reason") in ("replay_mismatch", "diff_mismatch")))
    print("  seconds: sum=%.0f mean=%.1f (per-task, 4 concurrent) wall=%s" % (sum(r["duration_seconds"] for r in recs),
          sum(r["duration_seconds"] for r in recs) / len(recs), json.loads((d / "summary.json").read_text())["wall_seconds"]))
    rules = collections.Counter(x.split(":")[0] for r in ok for x in r.get("locate_rules", []))
    print("  locate rules:", dict(rules))
    names = collections.Counter(n for r in ok for n in r["tool_names"])
    print("  tool names:", dict(names))
    for r in recs:
        if not r["resolved"]:
            print("   FAIL", r["instance_id"], r["failure_reason"], r["failure_detail"])
