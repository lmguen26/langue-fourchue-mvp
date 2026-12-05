import tempfile,unittest,sqlite3,json
from pathlib import Path
from server import Store

class VersionTests(unittest.TestCase):
    def test_frozen_recipe(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.sqlite"
            s=Store(p)
            x={"plan":{"id":"p","items":[{"slot":0,"id":"REC-1","sources":{"fr":"a","es":"b"}}]}}
            k="lf-v06-kitchen"
            self.assertEqual(s.write(k,json.dumps(x),0),1)
            x["plan"]["items"][0]["sources"]["fr"]="changed"
            with self.assertRaises(ValueError): s.write(k,json.dumps(x),1)
            self.assertEqual(s.read()[k]["revision"],1)
            with sqlite3.connect(p) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM recipe_versions").fetchone()[0],2)
