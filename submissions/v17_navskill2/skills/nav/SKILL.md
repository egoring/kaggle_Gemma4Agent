---
name: nav
description: Compact code navigation in /workspace (read-only, stdlib + git). find.py lists definitions, uses and test files for 1-5 symbols or strings; view.py prints 1-4 file regions with line numbers. Output is short and never truncated.
---

find.py: tool run_skill_script, skill_name nav, file_path scripts/find.py, args a list of 1-5 symbols or strings, for example MyClass.method and an exact error message.
view.py: tool run_skill_script, skill_name nav, file_path scripts/view.py, args a list of 1-4 targets, for example pkg/module.py:120 and pkg/other.py:300-340.
