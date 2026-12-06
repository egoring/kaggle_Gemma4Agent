"""Build submissions/v0_sample = official sample_submission + Ryan Holbrook notebook's sampling.yaml override (only change)."""
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
dst = ROOT / "submissions/v0_sample"
shutil.rmtree(dst, ignore_errors=True)
shutil.copytree(ROOT / "data/raw/sample_submission", dst)
# text copied verbatim from ryanholbrook/getting-started-gemma-4-developer-agent, cell "Ensure sampling.yaml omits thinking_level"
(dst / "configs/sampling.yaml").write_text(
    'temperature: 0.2\n' 'top_p: 0.95\n' 'max_output_tokens: 16384\n'
    'thinking_config:\n' '  thinking_budget: 4096\n' '  include_thoughts: true\n', encoding="utf-8")
print("built", dst)
