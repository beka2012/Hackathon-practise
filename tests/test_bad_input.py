import csv, io, json, threading, unittest
from http.server import ThreadingHTTPServer
from urllib import request, error
from pathlib import Path
from risk_engine import load_csv
from app import Handler

HEADER="transaction_id,timestamp,sender_account,receiver_account,amount,channel,city,sender_account_age_days\n"
GOOD="X,2026-01-01 12:00:00,A,B,1000,card,City,10\n"
BAD={
 "empty":"",
 "header_only":HEADER,
 "missing_column":HEADER.replace(",amount","")+GOOD.replace(",1000",""),
 "duplicate_id":HEADER+GOOD+GOOD,
 "non_numeric_amount":HEADER+GOOD.replace("1000","abc"),
 "negative":HEADER+GOOD.replace("1000","-10"),
 "zero":HEADER+GOOD.replace("1000","0"),
 "nan":HEADER+GOOD.replace("1000","NaN"),
 "infinity":HEADER+GOOD.replace("1000","Infinity"),
 "excessive_amount":HEADER+GOOD.replace("1000","1e300"),
 "invalid_date":HEADER+GOOD.replace("2026-01-01","2026-02-30"),
 "date_only":HEADER+GOOD.replace(" 12:00:00",""),
 "missing_cell":HEADER+GOOD.replace(",City,",",,"),
 "missing_last_value":HEADER+GOOD.replace(",10\n","\n"),
 "extra_cell":HEADER+GOOD.replace(",10\n",",10,unexpected\n"),
 "duplicate_column":HEADER.replace("channel","amount")+GOOD,
 "malformed_quote":HEADER+GOOD.replace("City","\"City"),
 "invalid_age":HEADER+GOOD.replace(",10\n",",-1\n"),
 "timezone":HEADER+GOOD.replace("12:00:00","12:00:00+05:00"),
}
class BadInputTests(unittest.TestCase):
    def test_bad_cases_all_fail_usefully(self):
        for name,raw in BAD.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as e: load_csv(raw)
                self.assertTrue(str(e.exception))
    def test_errors_are_localized_and_identify_duplicate(self):
        expected={"non_numeric_amount":"Строка 2: Сумма должна быть числом", "invalid_date":"Строка 2: Некорректная дата или время", "duplicate_id":"Строка 3: Повторяющийся ID транзакции: X"}
        for name,message in expected.items():
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as e: load_csv(BAD[name])
                self.assertIn(message,str(e.exception))
    def test_valid_utf8_bom_and_iso_t(self):
        row=GOOD.replace(" 12:00:00","T12:00:00")
        self.assertEqual(load_csv("\ufeff"+HEADER+row)[0]["transaction_id"],"X")
    def test_invalid_upload_and_recovery(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        url=f"http://127.0.0.1:{server.server_port}/api/analyze"
        try:
            for name,raw in BAD.items():
                with self.subTest(name=name):
                    req=request.Request(url,data=raw.encode("utf-8"),headers={"Content-Type":"text/csv"})
                    with self.assertRaises(error.HTTPError) as e: request.urlopen(req,timeout=5)
                    with e.exception as response:
                        self.assertEqual(response.code,400)
                        self.assertTrue(json.load(response)["error"])
            with request.urlopen(request.Request(url,data=(HEADER+GOOD).encode(),headers={"Content-Type":"text/csv"}),timeout=5) as response:
                self.assertEqual(json.load(response)["summary"]["transactions"],1)
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=3)
if __name__=="__main__": unittest.main()

