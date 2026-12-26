"""Reproducibility check for the organizer's synthetic dataset and local HTTP app."""
import csv, io, json, threading, hashlib
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib import request
from risk_engine import load_csv, analyze, export_results
from app import Handler
ROOT = Path(__file__).resolve().parent

def parse_result(text):
    reader=csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    assert reader.fieldnames==["transaction_id","risk_score"], reader.fieldnames
    rows=list(reader)
    assert len(rows)==1000, len(rows)
    mapping={r["transaction_id"]:int(r["risk_score"]) for r in rows}
    assert len(mapping)==1000 and all(0<=s<=100 for s in mapping.values())
    return mapping

def main():
    raw=(ROOT/"transactions.csv").read_text(encoding="utf-8-sig")
    rows=load_csv(raw); report=analyze(rows)
    expected=parse_result((ROOT/"results.csv").read_text(encoding="utf-8-sig"))
    generated=parse_result(export_results(report))
    assert set(expected)=={r["transaction_id"] for r in rows}
    assert expected==generated, "results.csv differs from code"
    assert report["summary"]["transactions"]==1000
    assert report["summary"]["accounts"]==205
    assert report["summary"]["total_amount"]==52570190
    assert all(0<=a["risk_score"]<=100 and 1<=len(a["reasons"])<=3 for a in report["accounts"])
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    url=f"http://127.0.0.1:{server.server_port}"
    try:
        with request.urlopen(url+"/",timeout=5) as resp:
            assert resp.status==200 and "TRACE" in resp.read().decode("utf-8-sig")
        with request.urlopen(url+"/api/demo",timeout=5) as resp:
            demo=json.load(resp)
        with request.urlopen(request.Request(url+"/api/analyze",data=raw.encode("utf-8"),headers={"Content-Type":"text/csv"}),timeout=5) as resp:
            uploaded=json.load(resp)
        for x in (demo,uploaded):
            assert parse_result(export_results(x))==expected
            assert x["summary"]==report["summary"]
        print("PASS: HTML, demo API, CSV upload; all 1000 scores identical")
        print("Summary:",json.dumps(report["summary"],ensure_ascii=False))
        print("Normalized results SHA256:",hashlib.sha256(export_results(report).encode()).hexdigest())
    finally:
        server.shutdown();server.server_close();thread.join(timeout=3)
if __name__=="__main__": main()

