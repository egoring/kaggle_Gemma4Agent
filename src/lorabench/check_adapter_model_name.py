"""check_adapter_model_name.py : S1 서버가 만드는 모델 레지스트리로 v21_loradummy 를 컴파일했을 때 에이전트가 부르는 모델명을 CPU 에서 확인한다 (t_3042a301).
서버를 띄우지 않는다(VllmServer.create_model_registry 는 서버 기동 없이 LiteLlm 객체만 만든다). 기대: openai/attnmlp (= vLLM --lora-modules 이름). 실패하면 exit 1.
사용: .venv_h0211/bin/python src/lorabench/check_adapter_model_name.py [bundle_dir] [adapter_stage_dir]
adapter_stage_dir 은 adapters/{attn,attnmlp}/ 가 있는 폴더(기본 data/lora_dummy 를 임시 stage 로 하드링크)."""
import os
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent.parent
bundle = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "submissions" / "v21_loradummy"
stage = Path(sys.argv[2]) if len(sys.argv) > 2 else None

from adk_submission import VllmConfig, VllmServer, compile_submission, discover_adapters  # noqa: E402
from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS, build_submission_limits  # noqa: E402
from swegemma.tools import create_tools  # noqa: E402

tmp = None
if stage is None:
    tmp = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
    stage = Path(tmp)
    for v in ("attn", "attnmlp"):
        (stage / "adapters" / v).mkdir(parents=True)
        for f in ("adapter_config.json", "adapter_model.safetensors"):
            os.link(ROOT / "data" / "lora_dummy" / v / f, stage / "adapters" / v / f)
S1 = discover_adapters(str(stage), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
cfg = VllmConfig(model="/kaggle/input/models/google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2", tool_call_parser="gemma4", reasoning_parser="gemma4",
                 default_chat_template_kwargs={"enable_thinking": True}, max_model_len=32768, tensor_parallel_size=4, gpu_memory_utilization=0.80,
                 enable_auto_tool_choice=True, enable_lora=True, max_loras=8, max_lora_rank=128, extra_args=[])
srv = VllmServer(cfg, adapter_manifest=S1)
cmd = srv.build_cmd()
print("S1 서버 명령(LoRA 부분):", " ".join(cmd[cmd.index("--enable-lora"):]))
print("S0 서버 명령에 LoRA 플래그 수:", sum(VllmServer(cfg, adapter_manifest=None).build_cmd().count(f) for f in ("--enable-lora", "--max-loras", "--max-lora-rank", "--lora-modules")))
reg = srv.create_model_registry(aliases=["gemma-4-31b-it-qat-w4a16-ct"], model_prefix="openai/", api_key="EMPTY")
limits, gen = build_submission_limits()
manifest = discover_adapters(str(bundle), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
agent = compile_submission(submission_dir=bundle, tool_registry=create_tools(SimpleNamespace()), model_registry=reg, limits=limits, generation_constraints=gen, adapter_manifest=manifest)
name = getattr(agent.model, "model", agent.model)
print("번들 어댑터:", {k: a.rank for k, a in manifest.adapters.items()}, "| S1 어댑터:", {k: a.rank for k, a in S1.adapters.items()})
print("컴파일된 에이전트의 모델명:", name)
if tmp:
    shutil.rmtree(tmp, ignore_errors=True)
sys.exit(0 if name == "openai/attnmlp" else 1)
