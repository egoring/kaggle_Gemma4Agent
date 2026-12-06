"""가짜 OpenAI 호환 서버 (t_58308f6b): 요청 본문 전체를 jsonl 로 남기고, 정해진 대본대로 도구 호출을 돌려준다.
사용: python3 fakellm.py <포트> <로그 jsonl> [prompt_tokens=16000]
대본: tools 가 있는 요청 1..40번째(예산 게이트 시험: 상한 34를 넘겨 부른다, submit_patch 안 함) -> run_command(echo turn N), 9번째 -> submit_patch, 이후 -> 일반 텍스트 "Done."
tools 가 없는 요청(ADK 압축 요약기) -> 고정 요약문. usage.prompt_tokens 는 항상 인자 값(기본 16000 > 압축 문턱 14336)이라
ADK 토큰 문턱 압축(마지막 prompt_token_count 기준)이 첫 응답 뒤부터 걸린다. 모델이 아니므로 점수에 쓰지 않는다."""
import json, sys, time, threading, os
DELAY = float(os.environ.get('FAKE_DELAY', '0'))  # 도구 호출 응답 전 지연(초): 시간 게이트 시험
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG = int(sys.argv[1]), sys.argv[2]
PT = int(sys.argv[3]) if len(sys.argv) > 3 else 16000
state = {"tool_turn": 0}
lock = threading.Lock()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        d = json.loads(self.rfile.read(n) or b"{}")
        has_tools = bool(d.get("tools"))
        with lock:
            if has_tools:
                state["tool_turn"] += 1
            k = state["tool_turn"]
            with open(LOG, "a") as f:
                f.write(json.dumps({"t": time.time(), "kind": "agent" if has_tools else "summarizer", "tool_turn": k if has_tools else None,
                                    "stream": d.get("stream"), "body": d}, ensure_ascii=False) + "\n")
        if has_tools and DELAY:
            time.sleep(DELAY)
        msg = {"role": "assistant", "content": None}
        if not has_tools:
            msg["content"] = "FAKE-SUMMARY: earlier steps were summarized (echo commands only)."
        elif k <= 40:
            msg["tool_calls"] = [{"id": f"call_{k}", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": f"echo turn {k}"})}}]
        elif k == 9999:
            msg["tool_calls"] = [{"id": f"call_{k}", "type": "function", "function": {"name": "submit_patch", "arguments": "{}"}}]
        else:
            msg["content"] = "Done."
        out = {"id": f"fake-{time.time_ns()}", "object": "chat.completion", "created": int(time.time()), "model": d.get("model", "fake"),
               "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop"}],
               "usage": {"prompt_tokens": PT, "completion_tokens": 20, "total_tokens": PT + 20}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
