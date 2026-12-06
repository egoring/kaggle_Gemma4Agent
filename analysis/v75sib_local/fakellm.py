"""가짜 OpenAI 호환 서버 (t_d520dce4, v73fx_local/fakellm.py 에서 갈라짐): 요청 본문을 jsonl 로 남기고 대본대로 도구 호출을 돌려준다.
사용: python3 fakellm.py <포트> <로그 jsonl> [prompt_tokens=16000]
대본(tools 가 있는 요청 번호 k): k=1 파일 한 줄 추가(run_command, 비어 있지 않은 패치) -> k=2 `git grep -n fx_probe`(수정 뒤 grep 경로) -> k=3,4 echo -> k=5 submit_patch -> 이후 글 "Done"
tools 가 없는 요청(ADK 압축 요약기) -> 고정 요약문. 모델이 아니므로 점수에 쓰지 않는다: 도구 호출 파싱·grep 경로·submit_patch 경로·글 한 번으로 세션이 끝나는 경로만 확인한다."""
import json, os, sys, time, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG = int(sys.argv[1]), sys.argv[2]
PT = int(sys.argv[3]) if len(sys.argv) > 3 else 16000
SUBMIT_AT = 5
state = {"tool_turn": 0}
lock = threading.Lock()


def call(k, name, args):
    return [{"id": f"call_{k}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]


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
        msg = {"role": "assistant", "content": None}
        if not has_tools:
            msg["content"] = "FAKE-SUMMARY: earlier steps were summarized (echo commands only)."
        elif k == 1:
            msg["tool_calls"] = call(k, "run_command", {"command": "echo fx_probe >> fx_probe.txt"})
        elif k == 2:
            msg["tool_calls"] = call(k, "run_command", {"command": "git grep -n fx_probe"})
        elif k < SUBMIT_AT:
            msg["tool_calls"] = call(k, "run_command", {"command": f"echo turn {k}"})
        elif k == SUBMIT_AT:
            msg["tool_calls"] = call(k, "submit_patch", {})
        else:
            msg["content"] = "Done"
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
