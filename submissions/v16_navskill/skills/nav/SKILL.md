---
name: nav
description: Compact code navigation in /workspace (read-only, stdlib + git). find.py lists definitions, uses and test files for 1-5 symbols or strings; view.py prints 1-4 file regions with line numbers. Output is short and never truncated.
---

find.py: run_skill_script(skill_name="nav", file_path="scripts/find.py", args=["MyClass.method", "exact error message"])
view.py: run_skill_script(skill_name="nav", file_path="scripts/view.py", args=["pkg/module.py:120", "pkg/other.py:300-340"])
