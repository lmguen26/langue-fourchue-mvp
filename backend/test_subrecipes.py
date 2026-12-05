import json
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
import cooklang_native as native
from server import Store

def source(rid,lang,body,yield_amount=None,yield_unit="kg"):
    extra="" if yield_amount is None else f"yield_amount: {yield_amount}\nyield_unit: {yield_unit}\n"
    return f"---\ntitle: {rid}\nservings: 4\nrecipe_id: {rid}\nlanguage: {lang}\n{extra}---\n\n{body}"

def pair(rid,fr,es,amount=None,unit="kg"):
    return {"fr":source(rid,"fr",fr,amount,unit),"es":source(rid,"es",es,amount,unit)}

class SubrecipeTests(unittest.TestCase):
    def setUp(self):
        self.catalog=native.catalog()
        self.sauce=pair("REC-SAUCE","Cuire @Riz{1%kg}.","Cocer @Arroz{1000%g}.",2)
        self.dish=pair("REC-DISH","Ajouter @./REC-SAUCE{500%g} et @Poulet{1%kg}.","Añadir @./REC-SAUCE{0.5%kg} y @Pollo{1000%g}.")
        self.library={"REC-SAUCE":self.sauce}
    def test_expansion(self):
        parsed,totals,deps=native.expand(self.dish,self.catalog,self.library)
        self.assertEqual({x["key"]:x["amount"] for x in totals},{"chicken":1000,"rice":250})
        self.assertEqual(deps["REC-SAUCE"]["sources"],self.sauce)
        self.assertEqual(parsed["fr"]["references"][0]["key"],"REC-SAUCE")
    def test_nested(self):
        component=pair("REC-COMP","Ajouter @./REC-SAUCE{1%kg}.","Añadir @./REC-SAUCE{1000%g}.",1)
        root=pair("REC-ROOT","Ajouter @./REC-COMP{500%g}.","Añadir @./REC-COMP{500%g}.")
        _,totals,deps=native.expand(root,self.catalog,{**self.library,"REC-COMP":component})
        self.assertEqual(totals[0]["amount"],250)
        self.assertEqual(set(deps),{"REC-SAUCE","REC-COMP"})
    def test_reject_missing_cycle_yield_and_mismatch(self):
        with self.assertRaises(ValueError): native.expand(self.dish,self.catalog,{})
        cycle=pair("REC-SAUCE","Ajouter @./REC-DISH{1%kg}.","Añadir @./REC-DISH{1%kg}.",2)
        with self.assertRaises(ValueError): native.expand(self.dish,self.catalog,{"REC-SAUCE":cycle,"REC-DISH":self.dish})
        wrong=pair("REC-SAUCE","Cuire @Riz{1%kg}.","Cocer @Arroz{1%kg}.",2,"l")
        with self.assertRaises(ValueError): native.expand(self.dish,self.catalog,{"REC-SAUCE":wrong})
        with self.assertRaises(ValueError): native.expand(dict(self.dish,es=self.dish["es"].replace("0.5%kg","1%kg")),self.catalog,self.library)
    def test_atomic_frozen_dependencies(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.sqlite")
            items=[{"slot":i,"id":"REC-DISH","servings":4,"ingredients":[{"key":"chicken","q":1},{"key":"rice","q":0.25}],"sources":self.dish} for i in range(20)]
            plan={"id":"nested-plan","portions":4,"items":items,"subrecipes":self.library}
            actor={"id":None,"username":"test","role":"manager"}
            data={"request_id":"publish-nested","expected":0,"expected_stock":0,"plan":plan}
            result=store.command("publish",data,actor)
            self.assertEqual(store.command("publish",data,actor),result)
            with closing(store.connect()) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM plan_subrecipe_versions").fetchone()[0],40)
                self.assertEqual(db.execute("SELECT source FROM recipe_versions WHERE recipe_id='REC-SAUCE' AND language='fr'").fetchone()[0],self.sauce["fr"])
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
