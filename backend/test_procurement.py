import unittest,tempfile,json
from pathlib import Path
from contextlib import closing
from server import Store
import transactions

ACTOR={"id":None,"username":"test-manager","role":"manager"}

class ProcurementTests(unittest.TestCase):
    def test_publish_order_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.sqlite")
            plan={"id":"plan-test","portions":100,"items":[{"id":"REC-001","slot":i,"servings":100,"ingredients":[{"key":"rice","q":5}],"sources":{"fr":"---\ntitle: Riz\nservings: 100\nrecipe_id: REC-001\nlanguage: fr\n---\n\nCuire @Riz{5%kg}.","es":"---\ntitle: Arroz\nservings: 100\nrecipe_id: REC-001\nlanguage: es\n---\n\nCocer @Arroz{5%kg}."}} for i in range(20)]}
            publish={"request_id":"publish-test","expected":0,"expected_stock":0,"plan":plan}
            bad=json.loads(json.dumps(publish))
            bad["request_id"]="publish-mismatch"
            bad["plan"]["items"][19]["ingredients"][0]["q"]=6
            with self.assertRaises(ValueError): store.command("publish",bad,ACTOR)
            self.assertEqual(store.read(),{})
            with closing(store.connect()) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM plan_recipe_versions").fetchone()[0],0)
            original=json.dumps(publish,sort_keys=True)
            result=store.command("publish",publish,ACTOR)
            self.assertEqual(json.dumps(publish,sort_keys=True),original)
            self.assertEqual(store.command("publish",publish,ACTOR),result)
            with closing(store.connect()) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM plan_recipe_versions").fetchone()[0],40)
            store.write("lf-demo-prices-v04","date;supplier;ingredient_id;pack_kg;pack_price_cad\n2026-12-01;A;rice;10;12\n2026-12-01;B;rice;25;32\n",0)
            order={"request_id":"order-test","expected":1,"plan_id":"plan-test","week":0,"ingredient_id":"rice","price_date":"2026-12-01"}
            result=store.command("order",order,ACTOR)
            self.assertEqual(store.command("order",order,ACTOR),result)
            o=json.loads(result["value"])["orders"][0]
            self.assertEqual((o["supplier"],o["ordered"],o["total"]),("B",25,32))
            with self.assertRaises(transactions.Conflict):
                store.command("order",dict(order,request_id="order-other",expected=2),ACTOR)
            rec={"request_id":"receipt-test","expected":2,"order_id":"order-test","amount":25,"close":True}
            result=store.command("receipt",rec,ACTOR)
            self.assertEqual(store.command("receipt",rec,ACTOR),result)
            self.assertEqual(transactions.balance(json.loads(result["value"]),"rice"),25000)
            self.assertEqual(json.loads(result["value"])["orders"][0]["status"],"closed")
            with closing(store.connect()) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM business_commands").fetchone()[0],3)
    def test_invalid_plan_rolls_back(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.sqlite")
            with self.assertRaises(ValueError):
                store.command("publish",{"request_id":"invalid-plan","expected":0,"expected_stock":0,"plan":{"id":"bad","portions":1,"items":[]}},ACTOR)
            self.assertEqual(store.read(),{})
