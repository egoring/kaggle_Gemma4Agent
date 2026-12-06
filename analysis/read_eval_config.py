"""read_eval_config.py <bundle_dir> : 채점기 방식(yaml.safe_load -> evaluation 섹션 .get)으로 eval_config 4필드 출력."""
import sys, yaml
from pathlib import Path
c = yaml.safe_load(open(Path(sys.argv[1]) / "eval_config.yaml")) or {}
e = c.get("evaluation", {})
for k in ("timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns"):
    print(k, e.get(k))
try:
    from swegemma.config import SubmissionConfig  # noqa: F401
    print("swegemma import OK")
except Exception as ex:
    print("swegemma import:", ex)
