import json,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import skipUnless
from importlib.util import find_spec
from report import analyze

@skipUnless(find_spec("duckdb"),"Install optional analytics requirements")
class ReportTests(unittest.TestCase):
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.sqlite"
            with sqlite3.connect(p) as db:
                db.execute("CREATE TABLE state(key TEXT,value TEXT)")
            out=Path(d)/"out"
            analyze(p,out)
            self.assertTrue((out/"stock_balance.parquet").exists())
            self.assertEqual(json.loads((out/"manifest.json").read_text())["price_rows"],0)
