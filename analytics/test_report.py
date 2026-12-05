import json,sqlite3,tempfile,unittest,csv
from pathlib import Path
from unittest import skipUnless
from importlib.util import find_spec
from report import analyze

@skipUnless(find_spec("duckdb"),"Install optional analytics requirements")
class ReportTests(unittest.TestCase):
    def test_data(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.sqlite"
            with sqlite3.connect(p) as db:
                db.execute("CREATE TABLE state(key TEXT,value TEXT)")
                db.execute("INSERT INTO state VALUES(?,?)",("lf-demo-prices-v04","date;supplier;ingredient_id;pack_kg;pack_price_cad\n2026-12-01;Test;a;2;10\n"))
                db.execute("INSERT INTO state VALUES(?,?)",("lf-v08-simulations",json.dumps([{"at":"2026-12-01","economic":10,"selected":12}])))
            out=Path(d)/"out"
            analyze(p,out)
            with (out/"price_trends.csv").open() as handle:
                self.assertEqual(float(next(csv.DictReader(handle))["best_cad_per_kg"]),5)
            with (out/"simulations.csv").open() as handle:
                self.assertEqual(float(next(csv.DictReader(handle))["premium_cad"]),2)
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.sqlite"
            with sqlite3.connect(p) as db:
                db.execute("CREATE TABLE state(key TEXT,value TEXT)")
            out=Path(d)/"out"
            analyze(p,out)
            self.assertTrue((out/"stock_balance.parquet").exists())
            self.assertEqual(json.loads((out/"manifest.json").read_text())["price_rows"],0)
