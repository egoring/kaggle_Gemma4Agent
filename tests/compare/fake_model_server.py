"""스크립트된 가짜 OpenAI 호환 모델 서버 (t_c2e16052, 비교 불가·판정 미사용).

목적: v18 에서 도구 목록에 없는 edit_file 을 불렀을 때 하네스/ADK 가 어떻게 응답하는지(소프트 거부인지, 예외로 과제가 죽는지)를
e4b 가 우연히 부르기를 기다리지 않고 결정적으로 확인한다. 도구 결과(role=tool) 개수 n 에 따라 정해진 호출을 낸다:
  n=0 edit_file(인수 A) -> n=1 edit_file(같은 인수 A, M2 시험) -> n=2 read_file -> n=3 submit_patch -> 이후 평문 종료.
사용: python3 tests/compare/fake_model_server.py <port>   (stdlib 만)
"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

CALLS = [
    ("edit_file", {"path": "rich/repr.py", "old_string": "def auto(", "new_string": "def auto2("}),
    ("edit_file", {"path": "rich/repr.py", "old_string": "def auto(", "new_string": "def auto2("}),
    ("read_file", {"path": "rich/repr.py", "start_line": 1, "end_line": 5}),
    ("submit_patch", {}),
]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        n = sum(1 for m in body.get("messages", []) if m.get("role") == "tool")
        if n < len(CALLS):
            name, args = CALLS[n]
            msg = {"role": "assistant", "content": None, "tool_calls": [{"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
            fin = "tool_calls"
        else:
            msg, fin = {"role": "assistant", "content": "Done."}, "stop"
        resp = {"id": f"fake-{n}", "object": "chat.completion", "created": int(time.time()), "model": body.get("model", "fake"),
                "choices": [{"index": 0, "message": msg, "finish_reason": fin}], "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}}
        if body.get("stream"):   # 스트리밍 요청이면 한 덩어리 SSE 로 응답
            ch = {"index": 0, "delta": {**({"role": "assistant"}), **({"content": msg["content"]} if msg.get("content") else {}),
                                        **({"tool_calls": [{"index": 0, **msg["tool_calls"][0]}]} if msg.get("tool_calls") else {})}, "finish_reason": fin}
            data = "data: " + json.dumps({"id": resp["id"], "object": "chat.completion.chunk", "created": resp["created"], "model": resp["model"], "choices": [ch]}) + "\n\ndata: [DONE]\n\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(data.encode())
            return
        out = json.dumps(resp).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
