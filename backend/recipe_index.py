"""Build a disposable SQLite index from LF's explicit recipe-index export."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

def build(payload, destination):
    if payload.get("schema") != "lf.recipe-index.v1":
        raise ValueError("Unsupported index schema")
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("Use a new index file")
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(Path(__file__).with_name("recipe_index.sql").read_text())
        with db:
            db.executemany("INSERT INTO ingredients VALUES(:id,:fr,:es,:unit)", payload["ingredients"])
            db.executemany("INSERT INTO recipe_documents VALUES(:id,:language,:source,:sha256)",
                [dict(x, sha256=hashlib.sha256(x["source"].encode()).hexdigest()) for x in payload["documents"]])
            db.executemany("INSERT INTO recipe_occurrences VALUES(:recipe_id,:language,:ordinal,:step,:ingredient_id,:quantity_g)", payload["occurrences"])
            mismatch = db.execute("""
              SELECT recipe_id,ingredient_id FROM recipe_ingredient_totals
              GROUP BY recipe_id,ingredient_id HAVING count(*)<>2 OR min(quantity_g)<>max(quantity_g)
            """).fetchall()
            if mismatch:
                raise ValueError(f"FR/ES quantity mismatch: {mismatch}")
            if db.execute("SELECT id FROM recipe_documents GROUP BY id HAVING count(*)<>2").fetchone():
                raise ValueError("Missing bilingual document")
        # Index is a derived export, not a validated canonical parser result.
        with destination.open("xb"):
            pass
        try:
            target = sqlite3.connect(destination)
            try:
                db.backup(target)
            finally:
                target.close()
        except Exception:
            destination.unlink()
            raise
    finally:
        db.close()

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("export", type=Path)
    p.add_argument("destination", type=Path)
    a = p.parse_args()
    build(json.loads(a.export.read_text(encoding="utf-8")), a.destination)
