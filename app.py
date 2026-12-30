import json, os, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

HOST = "127.0.0.1:8765"
API = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
PRICES = {"turbo": 10, "pro": 25}
SIZES = ["960*1280", "1024*1024", "1280*720"]

def generate(data):
    key = data["key"].strip() or os.getenv("DASHSCOPE_API_KEY", "").strip()
    model, size, prompt = data["model"], data["size"], data["prompt"].strip()
    if not key or not prompt or model not in PRICES or size not in SIZES:
        raise ValueError
    body = {"model": "qwen-image-2.1-" + model,
            "input": {"messages": [{"role": "user", "content": [{"text": prompt}]}]},
            "parameters": {"size": size, "n": 1}}
    req = Request(API, json.dumps(body).encode(), {
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=180) as res:
            result = json.load(res)
    except HTTPError as e:
        return {"error": {401:"密钥无效，请检查北京区 API Key",403:"请检查模型权限和账户余额",429:"请求过于频繁，请稍后再试"}.get(e.code, f"百炼返回 HTTP {e.code}，请检查参数和模型权限")}
    try:
        parts = result["output"]["choices"][0]["message"]["content"]
        url = next(p["image"] for p in parts if p.get("image","").startswith("https://"))
        return {"url":url, "cents":PRICES[model]}
    except (KeyError, IndexError, StopIteration, TypeError, AttributeError):
        return {"error":"没有取得图片，请在百炼核对用量后再试。"}

class Handler(BaseHTTPRequestHandler):
    def reply(self, value, status=200):
        page = isinstance(value, bytes)
        payload = value if page else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if page else "application/json")+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.headers.get("Host") != HOST:
            return self.send_error(403)
        if self.path == "/":
            return self.reply(Path(__file__).with_name("index.html").read_bytes())
        if self.path == "/config":
            return self.reply({"prices":PRICES,"configured":bool(os.getenv("DASHSCOPE_API_KEY"))})
        self.send_error(404)

    def do_POST(self):
        if (self.path != "/generate" or self.headers.get("Host") != HOST or
            self.headers.get("Origin") != "http://"+HOST or self.headers.get("Content-Type") != "application/json"):
            return self.send_error(403)
        try:
            length = int(self.headers["Content-Length"])
            if not 0 < length <= 20000:
                raise ValueError
            answer = generate(json.loads(self.rfile.read(length)))
        except (KeyError, ValueError, TypeError, AttributeError):
            answer = {"error":"请检查提示词、参数和北京区 API Key。"}
        except OSError:
            answer = {"error":"连接失败或超时，请先核对百炼用量，避免重复扣费。"}
        self.reply(answer)

if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1",8765), Handler) as server:
        print("http://"+HOST)
        webbrowser.open("http://"+HOST)
        server.serve_forever()
