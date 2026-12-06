"""How many more v69 draws fit before the deadline.  Written 2026-11-23 13:35, corrected 14:40.  Arithmetic only.
Correction: the first version took draw 3 as not yet submitted (results/scoring_time.jsonl had no row for it; rows are written when a
score arrives).  The Kaggle submissions page shows it as 'Notebook Running', 20h ago at 14:10 and 21h ago at 14:26 KST on 11/23, and
results/presubmit has its PASS at 2026-11-22T08:41:16Z (17:41 KST).  It went in on 11/22 at about 17:45 KST.  Part A uses that; part B
is the first version's table, kept for the case that a day is lost later.
Rules used: one submission per competition day (the day changes at 09:00 KST); a submission that is still being scored blocks the next one;
a draw counts if its score arrives at least 12 hours before the deadline (2026-12-03 08:59 KST).
Scoring waits seen so far: 23.2, 24.1, 23.5 h and, for the last one (v73, 11/21), 31.5 h.
  python3 analysis/claude_1115/v69_schedule_1123.py > analysis/claude_1115/v69_schedule_1123_out.txt
"""
import datetime as dt
DEADLINE = dt.datetime(2026, 12, 3, 8, 59); NEED_BY = DEADLINE - dt.timedelta(hours=12)
def comp_day(t): return (t - dt.timedelta(hours=9)).date()
def next_day_start(t): return dt.datetime.combine(comp_day(t) + dt.timedelta(days=1), dt.time(9, 0))
def run(start, wait_h):
    # each next draw goes in as soon as the previous one is scored and a new competition day has begun
    t = start; out = []
    while True:
        score = t + dt.timedelta(hours=wait_h)
        if score > NEED_BY: break
        out.append((t, score))
        t = max(score, next_day_start(t))
    return out
f = lambda x: x.strftime("%m/%d %H:%M")
print("draws 1 and 2 are in (10 and 11).  The 4-draw rule needs 2 more, the 8-draw rule 6 more.")
print("each next draw is submitted as soon as the previous score is in (and a new competition day has begun)")
print()
print("A) as it stands: draw 3 was submitted on 11/22 at about 17:45 KST and is being scored")
D3 = dt.datetime(2026, 11, 22, 17, 45)
print("wait     draw 3 scored   draw 4 scored   draw 5   draw 6   draw 7   draw 8 scored   spare before the 12-hour mark")
for wait in (23.2, 24.1, 31.5):
    r = run(D3, wait); assert len(r) >= 6
    spare = (NEED_BY - r[5][1]).total_seconds() / 3600
    print(f"{wait:4.1f} h   {f(r[0][1])}     {f(r[1][1])}     {f(r[2][1])[:5]}    {f(r[3][1])[:5]}    {f(r[4][1])[:5]}    {f(r[5][1])}     {spare:5.1f} h ({spare / 24:.1f} days)")
for wait in (24.1, 31.5):
    lost = 0
    while True:                      # how many whole days can be lost (a draw going in one day late) and the 8th score still arrive in time
        r = run(D3, wait); last = r[5][1] + dt.timedelta(days=lost + 1)
        if last > NEED_BY: break
        lost += 1
    print(f"with waits of {wait} h the 8-draw rule still fits if at most {lost} whole days are lost on the way")
print()
print("B) first version (13:35), kept: if the series had to resume on these days")
print("resume              wait     more draws that fit   4 draws scored by    8 draws scored by")
for start in (dt.datetime(2026, 11, 23, 14, 0), dt.datetime(2026, 11, 24, 9, 30), dt.datetime(2026, 11, 25, 9, 30), dt.datetime(2026, 11, 26, 9, 30), dt.datetime(2026, 11, 27, 9, 30), dt.datetime(2026, 11, 29, 9, 30), dt.datetime(2026, 11, 30, 9, 30)):
    for wait in (24.1, 31.5):
        r = run(start, wait)
        d4 = f(r[1][1]) if len(r) >= 2 else "does not fit"; d8 = f(r[5][1]) if len(r) >= 6 else "does not fit"
        print(f"{f(start)}        {wait:4.1f} h   {len(r):2d}                    {d4:14s}       {d8}")
