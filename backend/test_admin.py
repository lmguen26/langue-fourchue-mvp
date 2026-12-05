import tempfile,unittest
from pathlib import Path
from admin import copy_verified,verify
from server import Store

class AdminTests(unittest.TestCase):
    def test_backup_restore_new_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"main.sqlite"
            s=Store(p)
            s.write("lf-v05-rules","{}",0)
            b=copy_verified(p,Path(d)/"backup.sqlite")
            r=copy_verified(b,Path(d)/"restored.sqlite")
            self.assertEqual(verify(r),[("lf-v05-rules",1)])
            with self.assertRaises(FileExistsError): copy_verified(b,r)
