"""로컬 로깅 프록시(선별용, 비교 불가 §1-2): 하네스 -> (이 프록시) -> ssh 터널(llama-server).
요청마다 시작/종료 시각, usage, llama-server timings(predicted_per_second 등), 사고(reasoning_content) 유무, 도구 호출 수를 jsonl 로 남긴다.
사용: python3 logproxy.py <포트> <로그 jsonl> [업스트림 포트=18080]"""
import sys, json, time, http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG = int(sys.argv[1]), sys.argv[2]
UP = ("127.0.0.1", int(sys.argv[3]) if len(sys.argv) > 3 else 18080)


def summarize(data: bytes, stream: bool):
    """응답 본문(JSON 또는 SSE)에서 사고/도구호출/usage/timings 를 뽑는다."""
    out = {"reasoning_chars": 0, "content_chars": 0, "n_tool_calls": 0, "usage": None, "timings": None, "finish": None}
    try:
        text = data.decode("utf-8", "replace")
        chunks = []
        if text.lstrip().startswith("data:") or stream:
            for ln in text.splitlines():
                if ln.startswith("data:") and "[DONE]" not in ln:
                    try:
                        chunks.append(json.loads(ln[5:].strip()))
                    except Exception:
                        pass
            tc_idx = set()
            for c in chunks:
                for ch in c.get("choices", []):
                    d = ch.get("delta") or {}
                    out["reasoning_chars"] += len(d.get("reasoning_content") or d.get("reasoning") or "")
                    out["content_chars"] += len(d.get("content") or "")
                    for t in d.get("tool_calls") or []:
                        tc_idx.add(t.get("index", 0))
                    if ch.get("finish_reason"):
                        out["finish"] = ch["finish_reason"]
                if c.get("usage"):
                    out["usage"] = c["usage"]
                if c.get("timings"):
                    out["timings"] = c["timings"]
            out["n_tool_calls"] = len(tc_idx)
        else:
            j = json.loads(text)
            for ch in j.get("choices", []):
                m = ch.get("message") or {}
                out["reasoning_chars"] += len(m.get("reasoning_content") or m.get("reasoning") or "")
                out["content_chars"] += len(m.get("content") or "")
                out["n_tool_calls"] += len(m.get("tool_calls") or [])
                out["finish"] = ch.get("finish_reason")
            out["usage"] = j.get("usage")
            out["timings"] = j.get("timings")
    except Exception as e:  # noqa: BLE001
        out["parse_err"] = repr(e)
    return out


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        c = http.client.HTTPConnection(*UP, timeout=60)
        c.request("GET", self.path)
        r = c.getresponse()
        data = r.read()
        self.send_response(r.status)
        self.send_header("Content-Type", r.getheader("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n)
        try:
            d = json.loads(body)
        except Exception:
            d = {}
        t0 = time.time()
        c = http.client.HTTPConnection(*UP, timeout=1800)
        hdr = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection")}
        c.request("POST", self.path, body, hdr)
        r = c.getresponse()
        data = r.read()
        t1 = time.time()
        rec = {"t0": t0, "t1": t1, "dur": round(t1 - t0, 3), "path": self.path, "status": r.status, "stream": bool(d.get("stream")),
               "n_msgs": len(d.get("messages", [])), "tools": sorted((t.get("function") or {}).get("name", "?") for t in d.get("tools", [])),
               "req_keys": {k: d.get(k) for k in ("temperature", "top_p", "top_k", "max_tokens", "presence_penalty", "stream") if k in d},
               "extra_keys": sorted(k for k in d if k not in ("messages", "tools", "model"))}
        rec.update(summarize(data, bool(d.get("stream"))))
        with open(LOG, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "content-length", "connection"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
