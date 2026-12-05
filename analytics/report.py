"""Offline DuckDB reporting from a consistent LF SQLite backup and optional recipe index.
No operational writes; reports are indicative, not accounting records."""
import argparse, csv, io, json, sqlite3
from pathlib import Path
from contextlib import closing
from decimal import Decimal

def extract(path):
    uri=Path(path).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True)) as db:
        db.execute("BEGIN")
        state=dict(db.execute("SELECT key,value FROM state"))
    prices=list(csv.DictReader(io.StringIO(state.get("lf-demo-prices-v04","")),delimiter=";"))
    stock=json.loads(state.get("lf-v07-stock",'{"moves":[],"orders":[]}'))
    sims=json.loads(state.get("lf-v08-simulations","[]"))
    return prices,stock,sims

def analyze(path, output, index=None):
    import duckdb
    prices,stock,sims=extract(path)
    output=Path(output)
    output.mkdir(parents=True,exist_ok=False)
    con=duckdb.connect()
    try:
        con.execute("CREATE TABLE offers(day DATE,supplier VARCHAR,ingredient VARCHAR,pack_kg DECIMAL(18,3),pack_cad DECIMAL(18,2))")
        rows=[(r["date"],r["supplier"],r["ingredient_id"],Decimal(r["pack_kg"]),Decimal(r["pack_price_cad"])) for r in prices]
        if rows: con.executemany("INSERT INTO offers VALUES (?,?,?,?,?)",rows)
        con.execute("CREATE TABLE moves(ingredient VARCHAR,delta_kg DECIMAL(18,3),kind VARCHAR)")
        rows=[(m["key"],Decimal(str(m["delta"])),m.get("type")) for m in stock.get("moves",[])]
        if rows: con.executemany("INSERT INTO moves VALUES (?,?,?)",rows)
        con.execute("CREATE TABLE simulations(created_at VARCHAR,scenario VARCHAR,portions INTEGER,economic DOUBLE,selected DOUBLE,diversity DOUBLE,distinct_recipes INTEGER)")
        rows=[(s.get("at"),s.get("scenario"),s.get("portions"),s.get("economic"),s.get("selected"),s.get("diversity"),s.get("distinct")) for s in sims]
        if rows: con.executemany("INSERT INTO simulations VALUES (?,?,?,?,?,?,?)",rows)
        queries={
          "supplier_prices":"SELECT day,supplier,ingredient,pack_kg,pack_cad,pack_cad/pack_kg AS cad_per_kg FROM offers ORDER BY day,supplier,ingredient",
          "price_trends":"SELECT day,ingredient,min(pack_cad/pack_kg) AS best_cad_per_kg,max(pack_cad/pack_kg) AS max_cad_per_kg,count(*) AS offers FROM offers GROUP BY day,ingredient ORDER BY day,ingredient",
          "stock_balance":"SELECT ingredient,sum(delta_kg) AS stock_kg,sum(CASE WHEN kind='loss' THEN -delta_kg ELSE 0 END) AS loss_kg FROM moves GROUP BY ingredient ORDER BY ingredient",
          "simulations":"SELECT *,selected-economic AS premium_cad FROM simulations ORDER BY created_at"
        }
        if index:
            with closing(sqlite3.connect(Path(index).resolve().as_uri()+"?mode=ro",uri=True)) as db:
                rows=db.execute("SELECT recipe_id,ingredient_id,quantity_g FROM recipe_ingredient_totals WHERE language='fr'").fetchall()
            con.execute("CREATE TABLE recipe_quantities(recipe_id VARCHAR,ingredient VARCHAR,quantity_g BIGINT)")
            if rows: con.executemany("INSERT INTO recipe_quantities VALUES (?,?,?)",rows)
            queries["recipe_cost"]="""WITH latest AS (SELECT ingredient,min(pack_cad/pack_kg) AS rate FROM offers WHERE day=(SELECT max(day) FROM offers) GROUP BY ingredient)
              SELECT recipe_id,CASE WHEN count(rate)=count(*) THEN sum(quantity_g/1000.0*rate) END AS reference_batch_cad,count(*)-count(rate) AS missing_prices
              FROM recipe_quantities LEFT JOIN latest USING(ingredient) GROUP BY recipe_id ORDER BY recipe_id"""
        for name,q in queries.items():
            rel=con.sql(q)
            rel.write_csv(str(output/(name+".csv")))
            rel.write_parquet(str(output/(name+".parquet")))
        (output/"manifest.json").write_text(json.dumps({"version":"0.9.5","reports":list(queries),"price_rows":len(prices),"stock_movements":len(stock.get("moves",[])),"simulations":len(sims),"limitations":["Latest-date offers only for recipe cost; null if missing price","No invoiced cost or margin","Recipe index is optional and client-derived"]},indent=2),encoding="utf-8")
    finally:
        con.close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("backup",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--index",type=Path)
    a=p.parse_args()
    analyze(a.backup,a.output,a.index)
