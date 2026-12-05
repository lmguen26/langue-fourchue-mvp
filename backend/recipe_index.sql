PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS ingredients (
 id TEXT PRIMARY KEY NOT NULL, fr TEXT NOT NULL, es TEXT NOT NULL,
 unit TEXT NOT NULL CHECK(unit='kg')
) STRICT;
CREATE TABLE IF NOT EXISTS recipe_documents (
 id TEXT NOT NULL, language TEXT NOT NULL CHECK(language IN ('fr','es')),
 source TEXT NOT NULL, sha256 TEXT NOT NULL CHECK(length(sha256)=64),
 PRIMARY KEY(id,language)
) STRICT;
CREATE TABLE IF NOT EXISTS recipe_occurrences (
 recipe_id TEXT NOT NULL, language TEXT NOT NULL, ordinal INTEGER NOT NULL CHECK(ordinal>=0),
 step INTEGER NOT NULL CHECK(step>=0), ingredient_id TEXT NOT NULL REFERENCES ingredients(id),
 quantity_g INTEGER NOT NULL CHECK(quantity_g>0),
 PRIMARY KEY(recipe_id,language,ordinal),
 FOREIGN KEY(recipe_id,language) REFERENCES recipe_documents(id,language)
) STRICT;
CREATE VIEW IF NOT EXISTS recipe_ingredient_totals AS
 SELECT recipe_id,language,ingredient_id,sum(quantity_g) AS quantity_g
 FROM recipe_occurrences GROUP BY recipe_id,language,ingredient_id;
