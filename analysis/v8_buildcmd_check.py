"""v8_lora_c1 번들에서 하네스 VllmServer.build_cmd 가 만드는 LoRA 플래그를 출력한다 (CPU, 서버 기동 없음)."""
import sys
from pathlib import Path
from adk_submission.discovery import discover_adapters
from adk_submission.server import VllmServer, VllmConfig
from swegemma.config import build_submission_limits

limits, _ = build_submission_limits()
b = Path(sys.argv[1] if len(sys.argv) > 1 else "submissions/v8_lora_c1")
m = discover_adapters(b, limits.adapter_extensions)
c = VllmServer(config=VllmConfig(model="/m"), adapter_manifest=m).build_cmd()
for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules"):
    if f in c:
        i = c.index(f)
        print(f, c[i + 1] if f != "--enable-lora" else "")
    else:
        print(f, "(없음)")
