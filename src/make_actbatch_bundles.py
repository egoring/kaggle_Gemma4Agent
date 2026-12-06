"""make_actbatch_bundles.py : v10_temp10 에서 v31_act / v32_batch 번들 폴더를 만든다 (설계 t_15c48e1d §번들, 문자 그대로).
system.md 의 `## Core Objective` 절 끝 빈 줄과 `## Workflow` 사이에 새 절 + 빈 줄을 삽입한다. 다른 파일은 복사만 한다.
사용: python3 src/make_actbatch_bundles.py   (이미 있는 번들 폴더는 덮어쓴다 — 채점·제출 전에만 쓸 것)
"""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V31 = '''## Run It, Don't Simulate It
- Never trace code by hand. When you want to know what a function does for a given
  input, run it: `python3 -c "from <module> import <func>; print(repr(<func>(...)))"`.
  One command is faster and exact; a page of mental simulation is usually wrong.
- Never restate a file or a function you just read in your reasoning — it is already in front of you.
- Keep each reasoning step short: decide the next tool call, make it, then reason about
  the result. If you catch yourself reasoning for more than a few paragraphs, stop and run a command.

'''
V32 = '''## Batch Independent Tool Calls
- When your next tool calls do not depend on each other — reading two ranges, grepping two
  symbols, reading a file and listing a directory — issue them together in ONE turn as
  multiple tool calls. They cost the same call budget but one turn of time.
- Never batch edits: make one edit_file call per turn and read its result.

'''


def main():
    src = ROOT / "submissions" / "v10_temp10"
    lines = (src / "prompts" / "system.md").read_bytes().decode("utf-8").split("\n")
    assert lines[3].startswith("Aim to") and lines[4] == "" and lines[5] == "## Workflow"
    for name, sec in (("v31_act", V31), ("v32_batch", V32)):
        d = ROOT / "submissions" / name
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(src, d, ignore=shutil.ignore_patterns("__pycache__"))
        new = "\n".join(lines[:5]) + "\n" + sec + "\n".join(lines[5:])
        (d / "prompts" / "system.md").write_bytes(new.encode("utf-8"))
        print("wrote", d)


if __name__ == "__main__":
    main()
