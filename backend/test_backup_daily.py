import tempfile,unittest
from pathlib import Path
from server import Store
from backup_daily import run

class BackupDailyTests(unittest.TestCase):
    def test_backup_and_preserve_unrelated(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); source=root/"db.sqlite"; Store(source)
            dest=root/"backups"; dest.mkdir()
            unrelated=dest/"other.sqlite"; unrelated.write_text("preserve")
            old=dest/"lf-20000101T000000000000Z.sqlite"; old.write_text("old")
            result=run(source,dest,30)
            self.assertTrue(result.exists())
            self.assertFalse(old.exists())
            self.assertEqual(unrelated.read_text(),"preserve")
