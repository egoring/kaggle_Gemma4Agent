"""Bronze chance of the two submissions Kaggle would count today, against the planned pair.  Written 2026-11-23.
Run from the repo root:
  python3 -I analysis/claude_1115/final2_selected_1123.py <outbox>/gemma4_notion_20261118/publb_20261118.csv analysis/claude_1115/publb_counts_20261123.txt > analysis/claude_1115/final2_selected_1123_out.txt
numpy only.  No team name is printed.

Read on the Kaggle submissions page, 2026-11-23 14:10 and again 14:26 KST (rendered text only):
  header 'Auto-selection candidates 2/2'; its tooltip says these are the submissions with the top public scores and that Kaggle
  may use them for the final score if the required number is not selected before the deadline.
  35 finished submissions, 2 boxes ticked: v69_nog_time10 run 2 (public 0.18, submitted 11/19) and v46_argguard run 1 (public 0.18, 11/08).
  v10_temp10 of 10/10 (0.17) and v12_noscratch of 10/13 (0.17), the pair in the team notes, are not ticked.
  Top row: v69_nog_time10 'series run 3/4', 'Notebook Running', 20h ago at 14:10 and 21h ago at 14:26 -> submitted 11/22 about 17:45 KST.
Read on the leaderboard page 14:25 KST: all 6,507 rows -> publb_counts_20261123.txt (counts only).  Tie order inside a score group,
from the teams with one submission (their 'last' age is the day the score was reached; never out of order in the four groups looked at):
  a score reached 15 days ago (11/08) stands behind 57.6-61.1 % of the 11-task group, 54.3-63.4 % of the 10-task group, 61.5-65.5 % of the 9-task group;
  a score reached 4 days ago (11/19) behind 88.7-96.7 %, 87.9-92.0 %, 88.3-93.6 %.  These came from the page rows and are not in the counts file.
  Our own place is in it: rank 1529, the 11-task group starts at 779 -> 750 of 1,261 ahead = 59.5 % (on 11/18: 790 of 1,161 = 68.0 %).

Field model and seed: final2_private_1121.py, whose first part is executed as it stands for each leaderboard (data, fit, simulate, ahead).
'planned' on the 11/18 leaderboard therefore repeats its 'keep v10 + v12' (28.3 % / 40.5 %).
tau = share of a tie group that stands ahead of a pick.  v10 0.05 and v12 0.10 (exact dates, 11/18 file).  For the two candidates three settings:
  as on the board today (v46 run 1 0.60, v69 run 2 0.90); if the groups keep filling from the back until the deadline (0.45, 0.75); as on 11/18-19 (0.70, 1.00).
A run of the 8-minute family: mean 9.56, SD 0.73 on the 58 public tasks (16 draws).  v46 run 1 is taken as such a run; v69 run 2 as the family + d.
"""
import contextlib, io, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "final2_private_1121.py")).read(); MARK = "\nsd_latent = "; assert SRC.count(MARK) == 1
HEAD = compile(SRC.split(MARK)[0], "final2_private_1121.py", "exec")
OUR_RANK_1123, GROUP11_START_1123 = 1529, 779

def load(csv_path):
    g = {"__name__": "f2"}; keep = sys.argv; sys.argv = [keep[0], csv_path]
    try:
        with contextlib.redirect_stdout(io.StringIO()): exec(HEAD, g)
    finally: sys.argv = keep
    return g

def counts_to_csv(path, out_path, our_score="0.18", our_n=35):
    rank = 0; placed = False
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("Rank,TeamId,TeamName,LastSubmissionDate,Score,SubmissionCount,TeamMemberUserNames\n")
        for line in open(path, encoding="utf-8"):
            if line.startswith("#") or not line.strip(): continue
            s, n, ent, body = [x.strip() for x in line.split("|")]
            cells = [tuple(map(int, c.split(":"))) for c in body.split()]
            assert sum(c for e, c in cells) == int(n) and sum(e * c for e, c in cells) == int(ent), s
            for e, c in cells:
                for _ in range(c):
                    rank += 1; name = f"r{rank}"
                    if not placed and s == our_score and e == our_n: name, placed = "T1", True
                    f.write(f"{rank},0,{name},,{s},{e},\n")
    assert placed
    return rank

PAIRS = [
    ("planned: v10 (10/10) + v12 (10/13)", (0.05, 0.0), (0.10, 0.0)),
    ("counted today: v46 run 1 (11/08) + v69 run 2 (11/19), tie places as today (0.60, 0.90), v69 = family", (0.60, 0.0), (0.90, 0.0)),
    ("   the same with v69 better by 0.5 task", (0.60, 0.0), (0.90, 0.5)),
    ("   the same with v69 better by 1.0 task", (0.60, 0.0), (0.90, 1.0)),
    ("counted today, tie places if the groups keep filling from the back (0.45, 0.75), v69 = family", (0.45, 0.0), (0.75, 0.0)),
    ("   the same with v69 better by 0.5 task", (0.45, 0.0), (0.75, 0.5)),
    ("   the same with v69 better by 1.0 task", (0.45, 0.0), (0.75, 1.0)),
    ("counted today, tie places as on 11/18-19 (0.70, 1.00), v69 = family", (0.70, 0.0), (1.00, 0.0)),
    ("v10 (10/10) alone", (0.05, 0.0), None),
]
SCEN = [(sf, sh) for sf in (0.75, 1.05, 1.5, 1.75, 2.0) for sh in (1.0, 0.75, 0.5)]

def board(g, label, our_rank):
    hist = g["hist"]; ge = g["ge"]; n_all = len(g["rows"]); cut = int(0.10 * n_all)
    k = g["k_line"]; inside = cut - ge(k + 1)
    print(f"   {label}: {n_all} teams, bronze = first {cut} places.  Teams with at least 14 tasks {ge(14)}, 13: {ge(13)}, 12: {ge(12)}, 11: {ge(11)}, 10: {ge(10)}")
    print(f"      the line falls in the group with {k} tasks: {hist[k]} teams, {inside} of them inside ({100 * inside / hist[k]:.0f} %), {hist[k] - inside} outside")
    print(f"      our best public score is 11 tasks; our rank {our_rank}, {our_rank - cut} places below the line; the group with 11 tasks has {hist[11]} teams")

def run(g, label):
    np, math = g["np"], g["math"]; fit, simulate, ahead = g["fit"], g["simulate"], g["ahead"]
    SEED, N_SIM, CUT, SM, SS, MU, SD, PRIV_N = (g[k] for k in ("SEED", "N_SIM", "CUT", "SM", "SS", "MU_OURS", "SD_OURS", "PRIV_N"))
    sd_latent = math.sqrt(SD ** 2 - 1.0 / 12.0)
    res = [[] for _ in PAIRS]; lines = []; lls = []          # by position: two rows of PAIRS carry the same label
    print(f"\n   {label}: field without us {g['N']} teams, bronze = first {CUT} places")
    print("      field SD  draws   log-lik   private line (tasks of 62)        planned   counted today (0.60, 0.90, v69 = family)")
    for sf, sh in SCEN:
        rng = np.random.default_rng(SEED)
        post, exp_ge, ll = fit(sf, sh)
        counts = simulate(post, sf, rng)
        z = rng.standard_normal((4, N_SIM))
        draw = lambda mean, zz: np.clip(np.rint(mean * SM + zz * sd_latent * SS), 0, PRIV_N).astype(int)
        bronze = lambda p: float(np.mean(p + 1 <= CUT))
        cum_top = np.cumsum(counts[:, ::-1], axis=1)[:, ::-1]
        K = np.array([np.max(np.nonzero(row >= CUT)[0]) for row in cum_top]); kc = np.bincount(K, minlength=PRIV_N + 1)
        lines.append(int(kc.argmax())); lls.append(ll)
        for j, (name, a, b_) in enumerate(PAIRS):
            pa = ahead(draw(MU + a[1], z[0]), counts, a[0])
            res[j].append(bronze(pa) if b_ is None else bronze(np.minimum(pa, ahead(draw(MU + b_[1], z[1]), counts, b_[0]))))
        where = ", ".join(f"{k}: {100 * v / N_SIM:.0f}%" for k, v in enumerate(kc) if v)
        print(f"      {sf:7.2f}  {sh:5.2f}  {ll:8.0f}   {where:32s}  {100 * res[0][-1]:5.1f}%   {100 * res[1][-1]:5.1f}%")
    best = [i for i, (sf, sh) in enumerate(SCEN) if sf >= 1.5]; l11 = [i for i, k in enumerate(lines) if k == 11]; l12 = [i for i, k in enumerate(lines) if k == 12]
    top9 = sorted(sorted(range(15), key=lambda i: -lls[i])[:9])
    print(f"      private line mostly at 11 in {len(l11)} cases, at 12 in {len(l12)}, elsewhere in {15 - len(l11) - len(l12)}; the nine best log-likelihoods are the cases with a field SD of 1.5 or more: {top9 == best}")
    print("      bronze chance, average of: all 15 cases / the 9 cases with a field SD of 1.5 or more / the line-11 cases / the line-12 cases")
    for j, (name, a, b_) in enumerate(PAIRS):
        v = res[j]; assert len(v) == 15; av = lambda idx: f"{100 * sum(v[i] for i in idx) / len(idx):5.1f}%" if idx else "    - "
        print(f"      {name:100s} {av(range(15))}  {av(best)}  {av(l11)}  {av(l12)}")
    return res

if __name__ == "__main__":
    g18 = load(sys.argv[1])
    tmp = os.path.join(tempfile.mkdtemp(), "publb_20261123_from_counts.csv"); n23 = counts_to_csv(sys.argv[2], tmp); g23 = load(tmp)
    assert n23 == 6507 and g23["ge"](12) + 1 == GROUP11_START_1123
    print("1) the public leaderboard, 11/18 file and 11/23 page")
    board(g18, "11/18", g18["ours"][0]["rank"]); board(g23, "11/23", OUR_RANK_1123)
    ah = OUR_RANK_1123 - GROUP11_START_1123
    print(f"      our place inside the group with 11 tasks on 11/23: {ah} of {g23['hist'][11]} ahead = {100 * ah / g23['hist'][11]:.1f} % (reached on 11/08)")
    print("\n2) simulated private leaderboard: the pair Kaggle would count today against the planned pair")
    r18 = run(g18, "field fitted to the 11/18 leaderboard"); r23 = run(g23, "field fitted to the 11/23 leaderboard")
