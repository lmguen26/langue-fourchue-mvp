import json
import unittest
from pathlib import Path
import cooklang_native as native

ROOT=Path(__file__).resolve().parent.parent

class NativeCooklangTests(unittest.TestCase):
    def test_demo_corpus(self):
        catalog=native.catalog()
        for fr in sorted((ROOT/"cookbook"/"fr").glob("REC-*.cook")):
            with self.subTest(recipe=fr.name):
                es=ROOT/"cookbook"/"es"/fr.name
                pair=native.pair({"fr":fr.read_text(encoding="utf-8"),"es":es.read_text(encoding="utf-8")},catalog)
                self.assertEqual(pair["fr"]["id"],fr.stem)
                self.assertTrue(pair["fr"]["totals"])
        self.assertEqual(len(list((ROOT/"cookbook"/"fr").glob("REC-*.cook"))),20)

    def source(self,lang,body):
        return "---\ntitle: Test\nservings: 4\nrecipe_id: REC-TEST\nlanguage: "+lang+"\n---\n\n"+body

    def test_units_equipment_timers(self):
        c={"rice":{"fr":"Riz","es":"Arroz"},"water":{"fr":"Eau","es":"Agua"},"eggs":{"fr":"Oeufs","es":"Huevos"}}
        fr=self.source("fr","Mélanger @Riz{1%kg} et @Riz{250%g} avec @Eau{2%l} et @Oeufs{3} dans #bol{}. Cuire ~cuisson{5%minutes}.")
        es=self.source("es","Mezclar @Arroz{1250%g} con @Agua{2000%ml} y @Huevos{3} en #bol{}. Cocer ~coccion{5%minutes}.")
        p=native.pair({"fr":fr,"es":es},c)
        self.assertEqual({x["key"]:x["amount"] for x in p["fr"]["totals"]},{"rice":1250,"water":2000,"eggs":3})
        self.assertTrue(any(s["equipment"] for s in p["fr"]["steps"]))
        self.assertTrue(any(s["timers"] for s in p["fr"]["steps"]))
        with self.assertRaises(ValueError):
            native.pair({"fr":fr,"es":es.replace("2000%ml","2%kg")},c)

    def test_plan_mismatch(self):
        c=native.catalog()
        sources={"fr":self.source("fr","Cuire @Riz{1%kg}."),"es":self.source("es","Cocer @Arroz{1000%g}.")}
        item={"id":"REC-TEST","servings":4,"sources":sources,"ingredients":[{"key":"rice","q":2}]}
        with self.assertRaises(ValueError): native.validate_item(item,c)
        item["ingredients"][0]["q"]=1
        native.validate_item(item,c)
        self.assertIn("cooklang_index",item)
        self.assertEqual(item["fr"],"Test")

    def test_unknown_or_unquantified(self):
        for body in ("Ajouter @Inconnu{2%kg}.","Ajouter @Riz{}."):
            with self.assertRaises(ValueError): native.parse(self.source("fr",body),"fr",native.catalog())

    def test_declared_catalog_dimensions(self):
        c={"water":{"fr":"Eau","es":"Agua","unit":"l"},"eggs":{"fr":"Oeufs","es":"Huevos","unit":"un"}}
        good={"fr":self.source("fr","Ajouter @Eau{500%ml} et @Oeufs{2%un}."),"es":self.source("es","Añadir @Agua{0.5%l} y @Huevos{2}.")}
        p=native.pair(good,c)
        self.assertEqual({x["key"]:x["amount"] for x in p["fr"]["totals"]},{"water":500,"eggs":2})
        with self.assertRaises(ValueError):
            native.pair({**good,"fr":good["fr"].replace("500%ml","500%g")},c)
        with self.assertRaises(ValueError):
            native.validate_item({"id":"REC-TEST","servings":4,"sources":good,"ingredients":[]},c)
