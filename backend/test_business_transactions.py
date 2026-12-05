import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from contextlib import closing
from server import Store
import transactions

ACTOR={"id":None,"username":"test-manager","role":"manager"}

class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/"test.sqlite")
        self.store.write(transactions.KITCHEN,json.dumps({"plan":{"id":"plan-1","items":[{"id":"REC-1","slot":0,"servings":100,"ingredients":[{"key":"rice","q":5},{"key":"chicken","q":10}]}]},"batches":{}}),0)
    def adjust(self,key,amount,expected,request_id):
        return self.store.command("adjust",{"request_id":request_id,"expected":expected,"ingredient_id":key,"amount":amount,"kind":"opening","reason":"Test inventory"},ACTOR)
    def test_retry_and_conflict(self):
        first=self.adjust("rice",10,0,"adjust-001")
        self.assertEqual(first,self.adjust("rice",10,0,"adjust-001"))
        with self.assertRaises(transactions.Conflict):
            self.adjust("rice",11,0,"adjust-001")
        with self.assertRaises(transactions.Conflict):
            self.adjust("rice",10,0,"adjust-002")
        self.assertEqual(len(json.loads(self.store.read()[transactions.STOCK]["value"])["moves"]),1)
    def test_concurrent_adjustment(self):
        def run(i):
            try:
                self.adjust("rice",10,0,"parallel-"+str(i))
                return True
            except transactions.Conflict:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(run,[1,2])),1)
        self.assertEqual(self.store.read()[transactions.STOCK]["revision"],1)
    def test_consumption_rollback_and_replay(self):
        self.adjust("rice",10,0,"opening-rice")
        self.store.command("start",{"request_id":"start-001","expected":1,"plan_id":"plan-1","slot":0,"target":100},ACTOR)
        self.store.command("close",{"request_id":"close-001","expected":2,"plan_id":"plan-1","slot":0,"actual":95},ACTOR)
        data={"request_id":"consume-001","expected":1,"expected_kitchen":3,"plan_id":"plan-1","slot":0}
        before=self.store.read()
        with self.assertRaises(ValueError):
            self.store.command("consume",data,ACTOR)
        self.assertEqual(self.store.read(),before)
        self.adjust("chicken",20,1,"opening-chicken")
        data["expected"]=2
        result=self.store.command("consume",data,ACTOR)
        self.assertEqual(self.store.command("consume",data,ACTOR),result)
        state=self.store.read()
        stock=json.loads(state[transactions.STOCK]["value"])
        self.assertEqual(transactions.balance(stock,"rice"),5000)
        self.assertEqual(transactions.balance(stock,"chicken"),10000)
        self.assertTrue(json.loads(state[transactions.KITCHEN]["value"])["batches"]["plan-1:0"]["consumed_at"])
        with self.assertRaises(transactions.Conflict):
            self.store.command("consume",dict(data,request_id="consume-002",expected=3,expected_kitchen=4),ACTOR)
        with closing(self.store.connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM business_commands WHERE action='consume'").fetchone()[0],1)
    def test_units_and_negative_stock(self):
        self.adjust("rice",1,0,"opening-001")
        before=self.store.read()
        for q in (1.0001,2):
            with self.assertRaises(ValueError):
                self.store.command("adjust",{"request_id":"loss-0001","expected":1,"ingredient_id":"rice","amount":q,"kind":"loss","reason":"Test"},ACTOR)
        self.assertEqual(self.store.read(),before)
