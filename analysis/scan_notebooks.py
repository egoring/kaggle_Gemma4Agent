"""Per-notebook evidence scan: score mentions, sampling, eval_config, adapters, skills, tools, license."""
import re, glob, json, os
for txt in sorted(glob.glob("external_notebooks/*/*.txt")):
    d = os.path.dirname(txt); ref = os.path.basename(d).replace("__", "/", 1)
    t = open(txt).read()
    meta = json.load(open(d + "/kernel-metadata.json"))
    print("=" * 100); print(ref, "| title:", meta.get("title"), "| license:", meta.get("license", "(no field)"), "| gpu:", meta.get("enable_gpu"), "| machine:", meta.get("machine_shape"))
    lines = t.split("\n")
    def show(label, pat, n=5, w=230):
        hits = [(i + 1, l.strip()) for i, l in enumerate(lines) if re.search(pat, l)]
        for i, l in hits[:n]: print(f"  [{label}] L{i}: {l[:w]}")
    show("score", r"(?i)(\b0\.[01]\d\b.*(LB|score|public|leaderboard)|(LB|score|public|leaderboard).*\b0\.[01]\d\b)", 6)
    show("sampling", r"(temperature|top_p|thinking_budget|max_output_tokens)\s*[:=]", 4, 160)
    show("evalcfg", r"(max_time_minutes|max_tool_calls|max_turns|timeout_seconds)\s*[:=]", 4, 160)
    show("adapter", r"(?i)(adapter|lora).*(rank|r=|zero|no-op|train)", 3)
    show("skills", r"(?i)SKILL\.md|skills/", 2)
    show("license", r"(?i)licen[sc]e", 2)
    print("  n_lines", len(lines))
