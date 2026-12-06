"""로컬 로깅 프록시: LiteLLM -> (이 프록시) -> ollama. 요청 본문을 jsonl 로 남기고 그대로 전달한다 (v37 presence_penalty 전달 확인용).
사용: python3 logproxy.py <포트> <로그 jsonl>  /  업스트림 http://localhost:11434"""
import sys, json, time, http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG = int(sys.argv[1]), sys.argv[2]
UP = ("localhost", 11434)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n)
        try:
            d = json.loads(body)
        except Exception:
            d = {}
        keys = {k: d.get(k) for k in ("model", "temperature", "top_p", "top_k", "presence_penalty", "frequency_penalty", "max_tokens", "stream") if k in d}
        with open(LOG, "a") as f:
            f.write(json.dumps({"t": time.time(), "path": self.path, "keys": keys, "body_keys": sorted(d.keys()), "n_msgs": len(d.get("messages", [])), "tool_names": sorted((t.get("function") or {}).get("name", "?") for t in d.get("tools", [])), "body_nomsg": {k: v for k, v in d.items() if k not in ("messages", "tools")}}) + "\n")
        c = http.client.HTTPConnection(*UP, timeout=900)
        hdr = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection")}
        c.request("POST", self.path, body, hdr)
        r = c.getresponse()
        data = r.read()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "content-length", "connection"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
