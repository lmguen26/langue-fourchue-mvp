import tempfile, unittest, sqlite3
from pathlib import Path
from server import Store
class StoreTests(unittest.TestCase):
    def test_revision_backup(self):
        with tempfile.TemporaryDirectory() as d:
            db=Store(Path(d)/"main.sqlite")
            key="lf-v05-rules"
            self.assertEqual(db.read(),{})
            self.assertEqual(db.write(key,"{}",0),1)
            self.assertIsNone(db.write(key,'{"stale":true}',0))
            self.assertEqual(db.write(key,'{"ok":true}',1),2)
            self.assertEqual(db.read()[key]["revision"],2)
            with self.assertRaises(ValueError): db.write("bad","{}",0)
            with self.assertRaises(ValueError): db.write(key,"[]",2)
            target=Path(d)/"backup.sqlite"
            db.backup(target)
            self.assertEqual(Store(target).read(),db.read())
if __name__=="__main__": unittest.main()
