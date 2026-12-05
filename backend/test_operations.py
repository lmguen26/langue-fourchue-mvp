import json,tempfile,unittest
from pathlib import Path
from server import Store

class ReceiptTests(unittest.TestCase):
    def test_receipt_and_retry(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"x.sqlite")
            k="lf-v07-stock"
            s.write(k,json.dumps({"moves":[],"orders":[{"id":"o","key":"a","status":"open","received":0,"ordered":5,"receipts":[]}]}),0)
            cmd={"order_id":"o","amount":2,"close":False,"request_id":"request-001","expected":1}
            result=s.receive(cmd)
            self.assertEqual(result["revision"],2)
            self.assertEqual(s.receive(cmd),result)
            cmd=dict(cmd,request_id="request-002")
            self.assertIsNone(s.receive(cmd))
            self.assertEqual(len(json.loads(s.read()[k]["value"])["moves"]),1)
