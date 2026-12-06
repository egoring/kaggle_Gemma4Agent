"""가짜 OpenAI 호환 서버 v58 (t_72644548): 요청 본문 전체를 jsonl 로 남기고 시나리오 대본대로 도구 호출을 돌려준다.
사용: python3 fakellm58.py <포트> <로그 jsonl> <시나리오>
에이전트 구분: tools 에 'editor' 가 있으면 루트, 'edit_file' 이 있고 'editor' 가 없으면 editor, tools 없음 = ADK 요약기.
시나리오: main / ambiguous / budget  (아래 SCRIPTS). 모델이 아니므로 점수에 쓰지 않는다."""
import json, sys, time, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG, SCN = int(sys.argv[1]), sys.argv[2], sys.argv[3]
T = lambda name, **a: ("tool", name, a)
X = lambda s: ("text", s)
REQ = "Create zz_probe.py containing `x = 1`, then replace `x = 1` with `x = 2` in it."
SCRIPTS = {
    "main": {
        "root": [T("run_command", command="echo explore"), T("editor", request=REQ), T("submit_patch"), X("Done.")],
        "editor": [T("write_file", filepath="zz_probe.py", content="x = 1\n"),
                   T("edit_file", filepath="zz_probe.py", old_string="x = 1", new_string="x = 2"),
                   T("read_file", filepath="zz_probe.py"), X("Edited zz_probe.py line 1 (x = 1 -> x = 2).")],
    },
    "ambiguous": {
        "root": [T("run_command", command="echo explore"), T("editor", request="fix it"), T("run_command", command="echo after-editor"), T("submit_patch"), X("Done.")],
        "editor": [X("Ambiguous: I need the file path, the exact code to replace, and the replacement.")],
    },
    # 예산(28) 집계: 루트 run_command 14 + editor 내부 read_file 16 -> 합계가 28 을 넘으면 BudgetExceeded 가 보인다.
    "budget": {
        "root": [T("run_command", command=f"echo r{i}") for i in range(14)] + [T("editor", request=REQ), T("run_command", command="echo late"), T("submit_patch"), X("Done.")],
        "editor": [T("read_file", filepath="README.md") for i in range(16)] + [X("read done")],
    },
}[SCN]
cursor = {"root": 0, "editor": 0}
lock = threading.Lock()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        d = json.loads(self.rfile.read(n) or b"{}")
        names = [t["function"]["name"] for t in d.get("tools") or []]
        agent = "summarizer" if not names else ("root" if "editor" in names else "editor")
        with lock:
            if agent == "summarizer":
                step, k = X("FAKE-SUMMARY: earlier steps summarized."), None
            else:
                k = cursor[agent]; cursor[agent] += 1
                st = SCRIPTS[agent]
                step = st[k] if k < len(st) else X("Done.")
            with open(LOG, "a") as f:
                f.write(json.dumps({"t": time.time(), "agent": agent, "idx": k, "tools": names, "step": [str(x) for x in step[:3]], "body": d}, ensure_ascii=False) + "\n")
        msg = {"role": "assistant", "content": None}
        if step[0] == "text":
            msg["content"] = step[1]
        else:
            msg["tool_calls"] = [{"id": f"call_{time.time_ns()}", "type": "function", "function": {"name": step[1], "arguments": json.dumps(step[2])}}]
        out = {"id": f"fake-{time.time_ns()}", "object": "chat.completion", "created": int(time.time()), "model": d.get("model", "fake"),
               "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop"}],
               "usage": {"prompt_tokens": 500, "completion_tokens": 20, "total_tokens": 520}}
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
