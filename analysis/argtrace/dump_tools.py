"""도구 스키마·시스템 프롬프트 덤프 (t_a935a524). .venv_h0211/bin/python 으로 실행 (swegemma 0.2.11 / adk_submission 0.2.13).

방법: 번들을 compile_submission(오프라인) -> ADK Runner 로 한 턴 실행하되, 모델 엔드포인트(OPENAI_BASE_URL)를 가짜 OpenAI 서버로 둔다.
LiteLlm 이 vLLM 에 보냈을 요청 본문(/chat/completions)의 tools·messages[0](system)를 그대로 잡아 저장한다.
가짜 서버는 도구 호출 없이 짧은 텍스트로 응답해 런을 즉시 끝낸다. GPU·실제 모델 불필요.
산출(gitignore, data/): data/replay/tools_<bundle>.json, data/replay/system_<bundle>.txt, data/replay/request_<bundle>.json
usage: .venv_h0211/bin/python analysis/argtrace/dump_tools.py v9_budgetfit v10_temp10 v16_navskill v17_navskill2
"""
import asyncio
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "replay"
CAPTURED = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        CAPTURED.append({"path": self.path, "body": body})
        resp = {"id": "x", "object": "chat.completion", "created": 0, "model": body.get("model", "m"),
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
        data = json.dumps(resp).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def start_server():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


async def run_once(bundle_dir):
    from adk_submission import compile_submission
    from adk_submission.discovery import discover_adapters
    from swegemma.cli import _build_cli_model_registry
    from swegemma.config import build_submission_limits
    from swegemma.tools import create_tools
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.agents.run_config import RunConfig
    from google.genai import types

    limits, gen = build_submission_limits()
    manifest = discover_adapters(bundle_dir, limits.adapter_extensions)
    agent = compile_submission(
        submission_dir=bundle_dir, tool_registry=create_tools(SimpleNamespace()),
        model_registry=_build_cli_model_registry(submission_dir=bundle_dir),
        limits=limits, generation_constraints=gen, adapter_manifest=manifest)
    ss = InMemorySessionService()
    runner = Runner(app_name="dump", agent=agent, session_service=ss)
    sess = await ss.create_session(app_name="dump", user_id="u")
    msg = types.Content(role="user", parts=[types.Part(text="hello")])
    async for _ in runner.run_async(user_id="u", session_id=sess.id, new_message=msg, run_config=RunConfig(max_llm_calls=1)):
        pass


def main(bundles):
    OUT.mkdir(parents=True, exist_ok=True)
    srv, port = start_server()
    os.environ["OPENAI_BASE_URL"] = f"http://127.0.0.1:{port}/v1"
    os.environ["OPENAI_API_KEY"] = "EMPTY"
    for b in bundles:
        CAPTURED.clear()
        asyncio.run(run_once(ROOT / "submissions" / b))
        reqs = [c for c in CAPTURED if "chat/completions" in c["path"]]
        assert reqs, f"{b}: 요청 캡처 실패 {CAPTURED[:1]}"
        body = reqs[0]["body"]
        (OUT / f"request_{b}.json").write_text(json.dumps(body, ensure_ascii=False, indent=1))
        (OUT / f"tools_{b}.json").write_text(json.dumps(body.get("tools") or [], ensure_ascii=False, indent=1))
        sysm = [m for m in body["messages"] if m["role"] == "system"]
        (OUT / f"system_{b}.txt").write_text(sysm[0]["content"] if sysm else "")
        extra = {k: v for k, v in body.items() if k not in ("messages", "tools")}
        print(b, "tools:", [t["function"]["name"] for t in body.get("tools") or []], "| system chars:",
              len(sysm[0]["content"]) if sysm else None, "| other keys:", json.dumps(extra, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
