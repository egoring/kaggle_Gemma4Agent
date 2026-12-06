"""Locate our team in the public tracker snapshot by its submission pattern (no names needed)."""
import json, sys, collections
d = json.load(open(sys.argv[1]))
hist, lb = d["history"], {str(r["team_id"]): r for r in d["leaderboard"]}
print("meta:", json.dumps(d["meta"], ensure_ascii=False)[:600])
# pattern from our own submission list: best-so-far 0.10 (10/02) -> 0.12 (10/06) -> 0.13 (10/08) -> 0.17 (10/10); no submissions 10/14-10/27
cands = []
for tid, ev in hist.items():
    days = collections.defaultdict(list)
    for e in ev:
        days[e["submitted_at"][:10]].append(e)
    def best_on(day):
        xs = [e["score"] for e in ev if e["submitted_at"][:10] <= day]
        return max(xs) if xs else None
    ok = (best_on("2026-10-02") == 0.10 and best_on("2026-10-05") == 0.10 and best_on("2026-10-06") == 0.12
          and best_on("2026-10-08") == 0.13 and best_on("2026-10-10") == 0.17 and best_on("2026-10-31") == 0.17)
    gap = not any("2026-10-14" <= e["submitted_at"][:10] <= "2026-10-27" for e in ev)
    if ok and gap:
        cands.append(tid)
print("candidates:", len(cands))
for tid in cands:
    r = lb.get(tid, {})
    print("team_id", tid, "| rank", r.get("rank"), "| score", r.get("score"), "| submission_count", r.get("submission_count"), "| last submitted_at", r.get("submitted_at"))
    for e in hist[tid]:
        print("   ", e["submitted_at"], "best", e["score"], "count", e["submission_count"], "rank_when_observed", e["rank_when_observed"], "baseline" if e["baseline"] else "")
