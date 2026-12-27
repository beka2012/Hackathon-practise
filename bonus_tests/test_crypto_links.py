import csv
import io
import json
from pathlib import Path
from threading import Thread
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from crypto_links import match, BANK_FIELDS, CRYPTO_FIELDS
from app import Handler

ROOT = Path(__file__).resolve().parents[1]
BANK = (ROOT / "crypto-demo-bank.csv").read_text(encoding="utf-8-sig")
CRYPTO = (ROOT / "crypto-demo-wallets.csv").read_text(encoding="utf-8-sig")

def make(fields, *rows):
    s = io.StringIO()
    writer = csv.writer(s)
    writer.writerow(fields)
    writer.writerows(rows)
    return s.getvalue()

def b(*rows):
    return make(BANK_FIELDS, *rows)

def c(*rows):
    return make(CRYPTO_FIELDS, *rows)

BASE = ("B1","2026-11-01 10:00:00","A","B","100000")
WALLET = ("C1","2026-11-01 10:00:00","W1","W2","100000")

class MatchingTests(unittest.TestCase):
    def test_demo_counts_and_ids(self):
        r = match(BANK, CRYPTO)
        self.assertEqual(r["summary"], dict(bank=7,crypto=7,unique=2,ambiguous=3,none=2,unmatched_crypto=2,pairs=6))
        by_id = {g["bank"]["id"]:g for g in r["groups"]}
        self.assertEqual([x["crypto"]["id"] for x in by_id["DEMO_B002"]["candidates"]],["DEMO_C002","DEMO_C003"])
        self.assertEqual(by_id["DEMO_B004"]["candidates"][0]["bank_candidate_count"],2)
        self.assertEqual(by_id["DEMO_B004"]["candidates"][0]["bank_candidate_ids"],["DEMO_B003","DEMO_B004"])
        self.assertEqual([x["id"] for x in r["unmatched_crypto"]],["DEMO_C005","DEMO_C007"])

    def test_unique(self):
        r = match(b(BASE),c(WALLET))
        self.assertEqual(r["groups"][0]["status"],"unique")
        self.assertEqual(r["groups"][0]["candidates"][0]["crypto"]["id"],"C1")
        self.assertEqual(r["groups"][0]["candidates"][0]["delta_amount_kzt"],"0.00")

    def test_ambiguous_forward_and_reverse(self):
        other = ("C2","2026-11-01 10:01:00","W3","W4","100010")
        r = match(b(BASE),c(WALLET,other))
        self.assertEqual(r["summary"]["ambiguous"],1)
        self.assertEqual(len(r["groups"][0]["candidates"]),2)
        r = match(b(BASE,("B2",*BASE[1:])),c(WALLET))
        self.assertEqual(r["summary"]["ambiguous"],2)
        self.assertEqual(r["summary"]["unique"],0)

    def test_boundary_inclusive_and_signed(self):
        plus = ("C1","2026-11-01 10:15:00","W1","W2","101000")
        minus = ("C2","2026-11-01 09:45:00","W1","W2","99000")
        far = ("C3","2026-11-01 10:15:01","W1","W2","100000")
        expensive = ("C4","2026-11-01 10:00:00","W1","W2","101000.01")
        r = match(b(BASE),c(plus,minus,far,expensive))
        self.assertEqual([(x["delta_amount_kzt"],x["delta_seconds"]) for x in r["groups"][0]["candidates"]],[("1000.00",900),("-1000.00",-900)])
        self.assertEqual(r["summary"]["unmatched_crypto"],2)

    def test_relative_threshold_decimal(self):
        bank = ("B","2026-11-01 10:00:00","A","B","25000.00")
        r = match(b(bank),c(("C1",*WALLET[1:-1],"25250"),("C2",*WALLET[1:-1],"25250.01")))
        self.assertEqual(r["summary"]["pairs"],1)

    def test_no_match(self):
        r = match(b(BASE),c(("C2",*WALLET[1:-1],"12345")))
        self.assertEqual(r["groups"][0]["status"],"none")
        self.assertEqual(r["summary"]["pairs"],0)
        self.assertEqual(r["summary"]["unmatched_crypto"],1)

    def test_empty_and_header_only(self):
        for bad in ("","  ",c()):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                match(BANK,bad)

    def test_wrong_header_and_missing_fields(self):
        for bad in ("a,b\n1,2",make(CRYPTO_FIELDS[:-1],WALLET[:-1]),c(("C1",*WALLET[1:-1],"")),make(CRYPTO_FIELDS,WALLET[:-1])):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                match(BANK,bad)
        with self.assertRaises(ValueError):
            match("x,y\n1,2",CRYPTO)

    def test_duplicate_ids(self):
        with self.assertRaisesRegex(ValueError,"C1"):
            match(BANK,c(WALLET,WALLET))
        with self.assertRaisesRegex(ValueError,"B1"):
            match(b(BASE,BASE),CRYPTO)

    def test_dates(self):
        for bad in ("2026-02-30 10:00:00","2026-11-01","2026-11-01 10:00:00+05:00","2026-11-01 24:00:00"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                match(BANK,c(("C1",bad,*WALLET[2:])))

    def test_amounts_and_malformed_csv(self):
        for bad in ("0","-1","NaN","Infinity","1e16","abc","1.001","1_000","1.230","1e2"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                match(BANK,c((*WALLET[:-1],bad)))
        for bad in (",".join(CRYPTO_FIELDS)+'\n"unclosed',make(CRYPTO_FIELDS+("timestamp",),(*WALLET,"x")), c((*WALLET,"extra"))):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                match(BANK,bad)

    def test_repeat_independent(self):
        self.assertEqual(match(BANK,CRYPTO)["summary"]["pairs"],6)
        self.assertEqual(match(b(BASE),c(("C2",*WALLET[1:-1],"1")))["summary"]["pairs"],0)
        self.assertEqual(match(BANK,CRYPTO)["summary"]["pairs"],6)

class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.thread=Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(3)
    def get(self,path):
        with urlopen(self.url+path,timeout=5) as response:
            return response.read()
    def post(self,bank,crypto):
        req=Request(self.url+"/api/crypto-analyze",data=json.dumps(dict(bank=bank,crypto=crypto)).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=5) as response:
            return json.load(response)
    def test_assets_endpoints_and_risk_isolation(self):
        before=self.get("/api/demo")
        self.assertIn(b"TRACE",self.get("/crypto"))
        self.assertIn(b"crypto_candidates.csv",self.get("/crypto.js"))
        self.assertEqual(self.post(BANK,CRYPTO)["summary"]["pairs"],6)
        self.assertEqual(self.post(b(BASE),c(("C2",*WALLET[1:-1],"1")))["summary"]["pairs"],0)
        with self.assertRaises(HTTPError) as error:
            self.post(BANK,"bad")
        self.assertEqual(error.exception.code,400)
        error.exception.close()
        self.assertEqual(self.get("/api/demo"),before)

if __name__ == "__main__":
    unittest.main()
