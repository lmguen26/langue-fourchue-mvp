import tempfile, unittest
from pathlib import Path
from server import Store

class TransactionTests(unittest.TestCase):
    def test_batch_atomic_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"x.sqlite")
            a={"key":"lf-v05-rules","value":"{}","expected":0}
            b={"key":"lf-v08-simulations","value":"[]","expected":0}
            self.assertEqual(s.write_many([a,b]),{a["key"]:1,b["key"]:1})
            a["expected"]=1
            self.assertIsNone(s.write_many([a,b]))
            self.assertEqual(s.read()[a["key"]]["revision"],1)
            with self.assertRaises(ValueError): s.write_many([a,a])
            with self.assertRaises(ValueError): s.write("lf-v07-stock",'{"moves":[{"key":"a","delta":-1}],"orders":[]}',0)
