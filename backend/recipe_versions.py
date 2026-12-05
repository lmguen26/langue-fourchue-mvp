"""Content-addressed archive of recipe sources used in frozen plans."""
import hashlib

def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS recipe_versions(recipe_id TEXT NOT NULL,language TEXT NOT NULL CHECK(language IN ('fr','es')),digest TEXT NOT NULL,source TEXT NOT NULL,PRIMARY KEY(recipe_id,language,digest)) STRICT")
    db.execute("CREATE TABLE IF NOT EXISTS plan_recipe_versions(plan_id TEXT NOT NULL,slot INTEGER NOT NULL,recipe_id TEXT NOT NULL,language TEXT NOT NULL,digest TEXT NOT NULL,PRIMARY KEY(plan_id,slot,language),FOREIGN KEY(recipe_id,language,digest) REFERENCES recipe_versions(recipe_id,language,digest)) STRICT")

    db.execute("""CREATE TABLE IF NOT EXISTS plan_subrecipe_versions(
        plan_id TEXT NOT NULL, slot INTEGER NOT NULL, recipe_id TEXT NOT NULL,
        language TEXT NOT NULL CHECK(language IN ('fr','es')), digest TEXT NOT NULL,
        PRIMARY KEY(plan_id,slot,recipe_id,language),
        FOREIGN KEY(recipe_id,language,digest) REFERENCES recipe_versions(recipe_id,language,digest)) STRICT""")

def archive_plan(db,plan):
    if not plan: return
    for item in plan.get("items",[]):
        src=item.get("sources")
        if not src: continue
        for lang in ("fr","es"):
            content=src[lang]
            if not isinstance(content,str) or not content: raise ValueError("Missing recipe source")
            digest=hashlib.sha256(content.encode("utf-8")).hexdigest()
            db.execute("INSERT OR IGNORE INTO recipe_versions VALUES(?,?,?,?)",(item["id"],lang,digest,content))
            db.execute("INSERT OR IGNORE INTO plan_recipe_versions VALUES(?,?,?,?,?)",(plan["id"],item["slot"],item["id"],lang,digest))
            row=db.execute("SELECT recipe_id,digest FROM plan_recipe_versions WHERE plan_id=? AND slot=? AND language=?",(plan["id"],item["slot"],lang)).fetchone()
            if row!=(item["id"],digest): raise ValueError("Frozen plan recipe cannot change")

        for rid,dependency in item.get("subrecipe_versions",{}).items():
            for lang in ("fr","es"):
                source=dependency["sources"][lang]
                digest=hashlib.sha256(source.encode("utf-8")).hexdigest()
                db.execute("INSERT OR IGNORE INTO recipe_versions VALUES(?,?,?,?)",(rid,lang,digest,source))
                db.execute("INSERT OR IGNORE INTO plan_subrecipe_versions VALUES(?,?,?,?,?)",(plan["id"],item["slot"],rid,lang,digest))
                row=db.execute("SELECT digest FROM plan_subrecipe_versions WHERE plan_id=? AND slot=? AND recipe_id=? AND language=?",(plan["id"],item["slot"],rid,lang)).fetchone()
                if row!=(digest,): raise ValueError("Frozen subrecipe cannot change")
