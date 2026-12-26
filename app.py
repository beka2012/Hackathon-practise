"""Local TRACE Lite web prototype; Python 3.10+, no external packages."""
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from risk_engine import analyze, load_csv

ROOT=Path(__file__).resolve().parent
class Handler(BaseHTTPRequestHandler):
    def send_content(self,data,content_type,status=200):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("X-Content-Type-Options","nosniff")
        self.end_headers()
        self.wfile.write(data)
    def send_json(self,obj,status=200):
        self.send_content(json.dumps(obj,ensure_ascii=False).encode("utf-8"),"application/json; charset=utf-8",status)
    def do_GET(self):
        path=urlparse(self.path).path
        if path=="/":
            self.send_content((ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        elif path=="/api/demo":
            self.send_json(analyze(load_csv((ROOT/"transactions.csv").read_text(encoding="utf-8-sig"))))
        else: self.send_json({"error":"Не найдено"},404)
    def do_POST(self):
        if urlparse(self.path).path!="/api/analyze":
            return self.send_json({"error":"Не найдено"},404)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=3_000_000: raise ValueError("Файл пуст или превышает 3 МБ")
            raw=self.rfile.read(size).decode("utf-8-sig")
            self.send_json(analyze(load_csv(raw)))
        except (ValueError,UnicodeError) as e: self.send_json({"error":str(e)},400)

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    a=parser.parse_args()
    print(f"TRACE Lite: http://127.0.0.1:{a.port}",flush=True)
    ThreadingHTTPServer(("127.0.0.1",a.port),Handler).serve_forever()

