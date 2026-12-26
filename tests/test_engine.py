import csv, io, unittest
from pathlib import Path
from risk_engine import load_csv, analyze, export_results
BASE=Path(__file__).resolve().parents[1]
HEADER="transaction_id,timestamp,sender_account,receiver_account,amount,channel,city,sender_account_age_days\n"
class TestEngine(unittest.TestCase):
    def test_demo_all_rows(self):
        report=analyze(load_csv((BASE/"transactions.csv").read_text(encoding="utf-8-sig")))
        self.assertEqual(report["summary"]["transactions"],1000)
        self.assertEqual(report["summary"]["accounts"],205)
        self.assertEqual(report["summary"]["total_amount"],52570190)
        output=list(csv.DictReader(io.StringIO(export_results(report))))
        self.assertEqual(len(output),1000)
        self.assertEqual(set(output[0]),{"transaction_id","risk_score"})
        self.assertTrue(all(0<=int(t["risk_score"])<=100 for t in output))
        self.assertTrue(all(1<=len(t["reasons"])<=3 for t in report["transactions"]))
        self.assertTrue(any(p["kind"]=="circle" for p in report["paths"]))
        self.assertTrue(any(p["kind"]=="chain" for p in report["paths"]))
    def test_invalid_csv(self):
        for data in ["","amount\n12",HEADER,HEADER+"X,2026-11-01 02:00:00,A,B,-1,card,City,1\n"]:
            with self.assertRaises(ValueError): load_csv(data)
    def test_simple(self):
        row="X,2026-11-01 12:00:00,A,B,1000,card,City,200\n"
        report=analyze(load_csv(HEADER+row))
        self.assertEqual(report["transactions"][0]["risk_score"],0)
        self.assertEqual(len(report["accounts"]),2)
    def test_duplicate(self):
        row="X,2026-11-01 12:00:00,A,B,1000,card,City,200\n"
        with self.assertRaises(ValueError): load_csv(HEADER+row+row)
if __name__=="__main__": unittest.main()

