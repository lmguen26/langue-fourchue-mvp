import tempfile, unittest, sqlite3
from pathlib import Path
from recipe_index import build

class IndexTests(unittest.TestCase):
    def fixture(self):
        return {"schema":"lf.recipe-index.v1","ingredients":[{"id":"a","fr":"A","es":"A","unit":"kg"}],"documents":[{"id":"REC-1","language":l,"source":"fixture "+l} for l in ("fr","es")],"occurrences":[{"recipe_id":"REC-1","language":l,"ordinal":0,"step":0,"ingredient_id":"a","quantity_g":1000} for l in ("fr","es")]}
    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"index.sqlite"
            build(self.fixture(),p)
            with sqlite3.connect(p) as db:
                self.assertEqual(db.execute("SELECT sum(quantity_g) FROM recipe_ingredient_totals").fetchone()[0],2000)
            with self.assertRaises(FileExistsError): build(self.fixture(),p)
    def test_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            x=self.fixture()
            x["occurrences"][1]["quantity_g"]=999
            p=Path(d)/"index.sqlite"
            with self.assertRaises(ValueError): build(x,p)
            self.assertFalse(p.exists())
if __name__=="__main__": unittest.main()
