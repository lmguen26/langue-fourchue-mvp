"""Versioned LF state envelope validation; not a full Cooklang parser."""
import csv, io, json, math
from datetime import date
from decimal import Decimal, InvalidOperation

def decode(value):
    def reject(s): raise ValueError("Non-finite JSON")
    return json.loads(value, parse_constant=reject)

def validate(key,value):
    if not isinstance(value,str): raise ValueError("Text required")
    if key=="lf-demo-prices-v04":
        reader=csv.DictReader(io.StringIO(value),delimiter=";")
        if reader.fieldnames!=["date","supplier","ingredient_id","pack_kg","pack_price_cad"]: raise ValueError("Price header")
        seen=set()
        for r in reader:
            if None in r or any(v is None for v in r.values()): raise ValueError("CSV row")
            date.fromisoformat(r["date"])
            k=(r["date"],r["supplier"],r["ingredient_id"])
            if not all(k) or k in seen: raise ValueError("Duplicate/empty offer")
            seen.add(k)
            for col in ("pack_kg","pack_price_cad"):
                try: x=Decimal(r[col])
                except InvalidOperation: raise ValueError("Invalid price")
                if not x.is_finite() or x<=0: raise ValueError("Invalid price")
        return
    x=decode(value)
    if not isinstance(x,list if key=="lf-v08-simulations" else dict): raise ValueError("Invalid JSON type")
    if key=="lf-v07-stock":
        for field in ("moves","orders"):
            if not isinstance(x.get(field),list): raise ValueError("Missing stock list")
        balances={}
        for m in x["moves"]:
            if not isinstance(m,dict): raise ValueError("Invalid movement")
            k=m.get("key"); q=m.get("delta")
            if not isinstance(k,str) or not k or type(q) not in (int,float) or not math.isfinite(q) or q==0: raise ValueError("Invalid movement")
            balances[k]=balances.get(k,Decimal(0))+Decimal(str(q))
            if balances[k]<0: raise ValueError("Negative stock")
    if key=="lf-v092-catalog":
        if not isinstance(x.get("ingredients"),dict) or not isinstance(x.get("recipes"),dict) or not isinstance(x.get("suppliers"),list): raise ValueError("Catalog envelope")
        for rid,r in x["recipes"].items():
            if not isinstance(r,dict) or r.get("id")!=rid: raise ValueError("Recipe identifier")
            if "sources" in r and (not isinstance(r["sources"],dict) or any(not isinstance(r["sources"].get(l),str) or not r["sources"][l].strip() for l in ("fr","es"))): raise ValueError("Cooklang sources required")
