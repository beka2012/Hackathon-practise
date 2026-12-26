import unittest
from risk_engine import load_csv, analyze

HEADER="transaction_id,timestamp,sender_account,receiver_account,amount,channel,city,sender_account_age_days\n"
def row(number,hour,src,dst,amount,minute=0,day=1,city="TestCity",age=400):
    return f"S{number},2026-01-{day:02d} {hour:02d}:{minute:02d}:00,{src},{dst},{amount},web,{city},{age}\n"
def report(*rows): return analyze(load_csv(HEADER+"".join(rows)))

class ScoringTests(unittest.TestCase):
    def test_slow_circle_detected_without_case_specific_ids(self):
        r=report(row(1,9,"A","B",200000),row(2,13,"B","C",195000),row(3,16,"C","A",190000))
        paths=[x for x in r["paths"] if x["kind"]=="circle"]
        self.assertEqual(len(paths),1)
        self.assertEqual(paths[0]["accounts"],["A","B","C","A"])
        for t in r["transactions"]:
            self.assertGreaterEqual(t["risk_score"],70)
            self.assertEqual(t["score_components"].get("circular_flow"),72)
            self.assertNotIn("transit",t["score_components"])
            self.assertNotIn("long_chain",t["score_components"])
    def test_circle_requires_retained_value(self):
        r=report(row(1,9,"A","B",200000),row(2,10,"B","C",100000),row(3,11,"C","A",150000))
        self.assertFalse(any(x["kind"]=="circle" for x in r["paths"]))
    def test_two_party_return_not_circle(self):
        r=report(row(1,9,"A","B",200000),row(2,10,"B","A",195000))
        self.assertFalse(any(x["kind"]=="circle" for x in r["paths"]))
    def test_repetition_and_burst_not_double_counted(self):
        # Four repeated near-threshold transfers also satisfy the burst condition.
        r=report(*(row(i,12,"A","B",49900,minute=i) for i in range(1,5)))
        for t in r["transactions"]:
            self.assertIn("burst",t["features"])
            self.assertIn("repeated_threshold",t["features"])
            self.assertEqual(t["score_components"],{"repeated_threshold":55})
            self.assertEqual(t["risk_score"],55)
    def test_sparse_history_and_isolated_large_transfer(self):
        rows=[row(1,12,"A","B",1000000)]
        rows += [row(i,13,"C",f"X{i}",1000,minute=i) for i in range(2,8)]
        t=next(t for t in report(*rows)["transactions"] if t["transaction_id"]=="S1")
        self.assertLess(t["risk_score"],40)
        self.assertEqual(t["score_components"].get("unusual_amount"),22)
        self.assertIn("личной истории мало",t["reasons"][0])
    def test_city_does_not_change_score(self):
        r=report(row(1,12,"A","B",1000,city="City1"),row(2,12,"C","D",1000,city="City2"))
        self.assertEqual([t["risk_score"] for t in r["transactions"]],[0,0])
    def test_order_independent(self):
        rows=[row(1,9,"A","B",200000),row(2,10,"B","C",195000),row(3,11,"C","A",190000)]
        self.assertEqual(report(*rows),report(*reversed(rows)))

if __name__=="__main__": unittest.main()

