#!/usr/bin/env python3
"""extract_coder_tools.py — v5 coder 가 실제로 모델에 보내는 요청(도구 선언 + system 지시문 + 컨텐츠 구조)을
하네스/ADK 코드 경로 그대로 통과시켜 잡아낸다 (CPU, 모델 서버 없음).

경로(하네스 agent_runner.py 와 같다):
  swegemma.tools.create_tools(ctx) -> adk_submission.compile_submission(v5 번들)
  -> google.adk Runner 로 SequentialAgent[explore, coder] 실행. 두 LlmAgent 의 model 만 스텁(BaseLlm)으로 바꿔
     (explore 스텁은 계획 텍스트를 내고 output_key 로 repair_plan 상태를 채움, coder 스텁은 요청을 기록)
  -> coder 에 도착한 LlmRequest 의 config.tools[0].function_declarations 를
     google.adk.models.lite_llm._function_declaration_to_tool_param (LiteLLM -> vLLM 으로 나가는 OpenAI tool 형식) 로 변환
  -> config.system_instruction 에서 v5 system.md 가 렌더링된 부분을 찾아 앞(pre)/뒤(post) 래퍼(ADK identity + skill 지시문)를 분리.

출력(data/lora_p1/):
  coder_tools.json         OpenAI tool 선언 리스트
  coder_system_wrap.json   {"pre":..., "post":..., "instruction_template_sha256":...}  학습/평가 system = pre + 데이터의 system + post
  coder_request_capture.json  디버깅용(coder 요청의 system / contents 요약)
사용: .venv/bin/python src/sft/extract_coder_tools.py
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BUNDLE = ROOT / "submissions" / "v5_hsiaosuan013"
OUT_DIR = ROOT / "data" / "lora_p1"

PD = "<<PROBLEM_DESCRIPTION_SENTINEL>>"
RP = "<<REPAIR_PLAN_SENTINEL>>"


def _walk(a):
    yield a
    for s in getattr(a, "sub_agents", []) or []:
        yield from _walk(s)


def capture(bundle: Path) -> dict:
    from adk_submission import compile_submission
    from adk_submission.discovery import discover_adapters
    from google.adk.agents.llm_agent import LlmAgent
    from google.adk.models.base_llm import BaseLlm
    from google.adk.models.lite_llm import _function_declaration_to_tool_param
    from google.adk.models.llm_response import LlmResponse
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from swegemma.config import build_submission_limits
    from swegemma.models.registry import setup_gemma_model_registry
    from swegemma.tools import create_tools

    captured: dict[str, dict] = {}

    class StubLlm(BaseLlm):
        model: str = "stub"
        reply: str = "ok"

        async def generate_content_async(self, llm_request, stream=False):
            captured[self.model] = {
                "system_instruction": llm_request.config.system_instruction,
                "tools": [[_function_declaration_to_tool_param(d) for d in (t.function_declarations or [])]
                          for t in (llm_request.config.tools or [])],
                "contents": [{"role": c.role, "parts": [(p.text or ("<fc:%s>" % p.function_call.name if p.function_call else
                                                              "<fr:%s>" % p.function_response.name if p.function_response else "<other>"))
                                                         for p in (c.parts or [])]} for c in (llm_request.contents or [])],
            }
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=self.reply)]))

    limits, gen = build_submission_limits()
    manifest = discover_adapters(bundle, limits.adapter_extensions)
    models = setup_gemma_model_registry(adapter_manifest=manifest)
    root = compile_submission(
        submission_dir=bundle, tool_registry=create_tools(SimpleNamespace()), model_registry=models,
        limits=limits, generation_constraints=gen, adapter_manifest=manifest,
    )
    llm_agents = [a for a in _walk(root) if isinstance(a, LlmAgent)]
    names = [a.name for a in llm_agents]
    coder = llm_agents[-1]
    for a in llm_agents:
        a.model = StubLlm(model=f"stub-{a.name}", reply=RP if a is not coder else "done")

    async def run():
        svc = InMemorySessionService()
        sess = await svc.create_session(app_name="cap", user_id="u", state={"problem_description": PD})
        runner = Runner(app_name="cap", agent=root, session_service=svc)
        async for _ in runner.run_async(user_id="u", session_id=sess.id,
                                        new_message=types.Content(role="user", parts=[types.Part(text="USER-PROMPT")])):
            pass

    asyncio.run(run())
    return {"agent_names": names, "coder": coder.name, "captured": captured}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    a = ap.parse_args(argv)
    bundle = a.bundle.resolve()
    cap = capture(bundle)
    req = cap["captured"][f"stub-{cap['coder']}"]
    assert len(req["tools"]) == 1, "coder 요청에 도구 그룹이 1개가 아님"
    tools = req["tools"][0]

    # system.md 를 sentinel 로 렌더링해 captured system_instruction 안에서 위치를 찾는다.
    tmpl = (bundle / "prompts" / "system.md").read_text(encoding="utf-8")
    rendered = tmpl.replace("{problem_description}", PD).replace("{repair_plan?}", RP)
    si = req["system_instruction"]
    idx = si.find(rendered)
    if idx < 0:  # ADK 가 앞뒤 공백을 다듬는 경우 대비
        idx = si.find(rendered.strip())
        rendered = rendered.strip()
    assert idx >= 0, "captured system_instruction 안에서 v5 system.md(렌더링)를 찾지 못함"
    pre, post = si[:idx], si[idx + len(rendered):]
    wrap = {"pre": pre, "post": post, "instruction_template": "submissions/v5_hsiaosuan013/prompts/system.md",
            "instruction_template_sha256": hashlib.sha256(tmpl.encode()).hexdigest(),
            "rendered_instruction_matches_captured_exactly": si == pre + rendered + post}
    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / "coder_tools.json").write_text(json.dumps(tools, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (a.out_dir / "coder_system_wrap.json").write_text(json.dumps(wrap, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (a.out_dir / "coder_request_capture.json").write_text(json.dumps(
        {"agent_names": cap["agent_names"], "coder": cap["coder"], "coder_contents": req["contents"],
         "system_instruction": si}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"agents={cap['agent_names']} coder={cap['coder']!r}")
    print(f"tools={[t['function']['name'] for t in tools]}")
    print(f"system pre={len(pre)} chars, post={len(post)} chars; coder contents={req['contents']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
