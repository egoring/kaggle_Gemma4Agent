"""List our competition submissions with the size Kaggle stores for each run's output (total_bytes).  Written 2026-11-23.

Why: forum topic 761004 (11/22-23) reports byte-identical resubmissions that finished COMPLETE with 0.00 and a total_bytes of 3,230,
where normal 31B runs show 84-103 KB, and one run with 0.03 at about a third of the usual size.  A small output means most patches were empty,
that is a backend failure and not a result of the bundle.  Our own records (analysis/notion/extract_submissions.py) do not keep this field.

  python3 analysis/claude_1115/submission_bytes_1123.py            # needs the Kaggle API credentials of the account; reads only
  python3 -I analysis/claude_1115/submission_bytes_1123.py --mock  # no network: runs the table logic on made-up rows

I ran only --mock.  The network call below is the same one extract_submissions.py makes (KaggleApi().competition_submissions);
the name of the size field is taken from the forum post and is looked up under several spellings.
"""
import statistics, sys
COMP = "gemma-4-developer-agent"
NAMES = ("total_bytes", "totalBytes", "total_size", "size")
# final_verify_plan_1123.md section 3-2: the fixed line for "candidate for invalid" = 60% of the median of the 35 runs that were
# scored on 2026-11-23 (106,673 bytes).  It is not recomputed.  The SMALL flag below uses a slightly different base (the median of
# the completed runs that scored 0.10 or more), so a run can carry SMALL and still be above the plan's line.  (added 2026-11-23 20:10 KST)
PLAN_SMALL = 64004

def size_of(s):
    for n in NAMES:
        v = s.get(n) if isinstance(s, dict) else getattr(s, n, None)
        if v not in (None, ""):
            try: return int(v)
            except (TypeError, ValueError): pass
    return None

def field(s, *names):
    for n in names:
        v = s.get(n) if isinstance(s, dict) else getattr(s, n, None)
        if v not in (None, ""): return v
    return ""

def fetch():
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi(); api.authenticate()
    out, tok = [], ""
    for _ in range(50):
        r = api.competition_submissions(COMP, page_size=100, page_token=tok) if tok else api.competition_submissions(COMP, page_size=100)
        out += [s for s in (r or []) if s is not None]
        tok = getattr(r, "next_page_token", "") or ""
        if not tok or len(r or []) < 100: break
    return out

def table(subs):
    rows = [(str(field(s, "ref")), str(field(s, "date"))[:19], str(field(s, "status")).split(".")[-1], str(field(s, "public_score", "publicScore")), size_of(s), str(field(s, "description"))[:44]) for s in subs]
    rows.sort(key=lambda r: r[1])
    have = [r[4] for r in rows if r[4] is not None and r[2] == "COMPLETE"]
    if not have:
        print("no size field found on the submission objects; fields tried: " + ", ".join(NAMES)); return 1
    normal = [r[4] for r in rows if r[4] is not None and r[2] == "COMPLETE" and r[3] not in ("", None) and float(r[3]) >= 0.10]
    med = statistics.median(normal or have)
    print(f"submissions {len(rows)}, with a size {len(have)}; median size of the completed runs that scored 0.10 or more: {med:.0f} bytes")
    print("ref        date (UTC)           status    public  bytes     of median  flag   description")
    for ref, date, status, pub, size, desc in rows:
        ratio = size / med if size is not None else None
        flag = "" if ratio is None else ("EMPTY" if ratio < 0.15 else ("SMALL" if ratio < 0.60 else ""))
        print(f"{ref:10s} {date:19s}  {status:8s}  {pub:6s}  {str(size) if size is not None else '-':>8s}  {('%.2f' % ratio) if ratio is not None else '-':>8s}   {flag:5s}  {desc}")
    print("EMPTY: under 15% of the median (the forum's 3,230-byte runs).  SMALL: under 60% (the forum's run with 0.03 was about a third).")
    under = [r[0] for r in rows if r[4] is not None and r[2] == "COMPLETE" and r[4] < PLAN_SMALL]
    print(f"plan section 3-2, fixed line {PLAN_SMALL:,} bytes: completed runs under it: " + (", ".join(under) if under else "none"))
    return 0

if __name__ == "__main__":
    if "--mock" in sys.argv:
        mock = [dict(ref=1, date="2026-11-15 00:00:00", status="SubmissionStatus.COMPLETE", public_score="0.20", total_bytes=90587, description="normal run"),
                dict(ref=2, date="2026-11-17 00:00:00", status="SubmissionStatus.COMPLETE", public_score="0.18", total_bytes=90951, description="normal run"),
                dict(ref=3, date="2026-11-21 00:00:00", status="SubmissionStatus.COMPLETE", public_score="0.00", total_bytes=3230, description="the forum's empty run"),
                dict(ref=4, date="2026-11-20 00:00:00", status="SubmissionStatus.COMPLETE", public_score="0.03", totalBytes="30000", description="a third of the usual size"),
                dict(ref=5, date="2026-11-22 00:00:00", status="SubmissionStatus.PENDING", public_score="", description="still running")]
        sys.exit(table(mock))
    sys.exit(table(fetch()))
