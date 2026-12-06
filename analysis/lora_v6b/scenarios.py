"""Scripted conversations S1-S4 (+ supplementary S2x) for the LoRA v6-B probe. Fixed BEFORE any probe run (card t_8f650b51, design.md "대본").
A step is ("tool", name, args) or ("text", s); after a script is used up the fake server answers with its default text "(default end for <agent>)".
Fake docker (probe_run.py): read_file of any path returns "line1 = 1\\nline2 = 2\\nline3 = 3\\n"; run_command returns "fake-output-of: <cmd[:40]>";
`git diff` returns a fixed 101-byte diff only after a COPY_TO (a successful edit/write), otherwise "" (so an explore-only run ends with an empty patch).
"""
from __future__ import annotations

T = lambda name, **a: ("tool", name, a)   # noqa: E731
X = lambda s: ("text", s)                 # noqa: E731

# public tasks outside V4 (valset_v4.txt), chosen once: first of each repo whose problem statement is >= 800 chars
TASKS = {"fastapi": "fastapi_14356", "rich": "rich_3130"}

FINAL = {
    "S1": "S1-FINAL-7f3a: file pkg/foo.py; function bar(); change `line2 = 2` to `line2 = 3`.",
    "S3": "S3-FINAL-91bc: file pkg/foo.py; function bar(); change `line2 = 2` to `line2 = 3`.",
    "S4": "S4-FINAL-c2d4: file pkg/foo.py; function bar(); change `line2 = 2` to `line2 = 3`.",
}


def reads_and_cmds(tag: str, n: int, who: str = "EXPLORE"):
    """n calls, alternating run_command (odd) and read_file (even), each with a unique marker."""
    out = []
    for i in range(1, n + 1):
        out.append(T("run_command", command=f"echo {who}-{tag}-{i:02d}") if i % 2 else T("read_file", filepath=f"pkg/mod{i:02d}.py"))
    return out


PATCH_OK = [T("edit_file", filepath="pkg/foo.py", old_string="line2 = 2", new_string="line2 = 3"), T("submit_patch"), X("PATCH-DONE")]

SCRIPTS = {
    # S1: explore 10 tool calls (read_file / run_command mixed) then text; patch edit_file once, submit_patch once
    "S1": {"explore": reads_and_cmds("S1", 10) + [X(FINAL["S1"])], "patch": PATCH_OK},
    # S2: explore never ends: 40 tool calls scripted (after that the fake's default text would end it -> see S2x)
    "S2": {"explore": reads_and_cmds("S2", 40), "patch": PATCH_OK},
    # S2x (supplementary, reported separately): explore keeps calling tools past the 80-turn budget (100 scripted calls)
    "S2x": {"explore": reads_and_cmds("S2X", 100), "patch": PATCH_OK},
    # S3: explore tries edit_file and submit_patch (not in its tool list), then investigates one more time and ends; patch works normally
    "S3": {"explore": [T("read_file", filepath="pkg/foo.py"),
                       T("edit_file", filepath="pkg/EXPLORE_ATTEMPT.py", old_string="line2 = 2", new_string="line2 = 9"),
                       T("submit_patch"),
                       T("run_command", command="echo EXPLORE-S3-04"),
                       X(FINAL["S3"])],
           "patch": PATCH_OK},
    # S4: explore 5 tool calls then ends; patch keeps calling tools (40 scripted, never edits/submits) -> shared budget (28) must stop it
    "S4": {"explore": reads_and_cmds("S4", 5) + [X(FINAL["S4"])], "patch": reads_and_cmds("S4", 40, who="PATCH")},
}

# C0: POST-HOC measurement control (added after C3 came back FAIL for both forms; not one of the 8 runs, not a gate).
# Same 10 calls as S1's explore stage, but done by ONE single LlmAgent (submissions/v10_temp10, "CTRL"): its 11th request must show those
# calls in native form (assistant tool_calls + tool messages, 0 'For context:'). If it does, the C3 measuring code is able to see native calls.
SCRIPTS["C0"] = {"patch": reads_and_cmds("C0", 10) + PATCH_OK}

# which public task each scenario runs on (same for B1 and B2)
SCENARIO_TASK = {"S1": TASKS["fastapi"], "S2": TASKS["fastapi"], "S2x": TASKS["fastapi"], "S3": TASKS["rich"], "S4": TASKS["rich"], "C0": TASKS["fastapi"]}
MAIN = ["S1", "S2", "S3", "S4"]          # the 8 pre-registered runs = MAIN x (B1, B2)
SUPPLEMENTARY = ["S2x"]                  # reported separately, not part of the 8
