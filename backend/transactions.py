"""Transactional commands for LF stock and production, with integer gram arithmetic.

Legacy state remains the compatibility representation in this version.
All state and command-journal changes occur on the same SQLite connection.
"""
import json
from copy import deepcopy
import hashlib
import csv, io
from recipe_versions import archive_plan
from operations import receipt
from state_validation import validate
import cooklang_native
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import datetime, timezone

STOCK="lf-v07-stock"
KITCHEN="lf-v06-kitchen"
CATALOG="lf-v092-catalog"
BASE_INGREDIENTS={"chicken","beef","pork","lentils","fish","rice","veg"}

class Conflict(Exception):
    pass

def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS business_commands(
        request_id TEXT PRIMARY KEY NOT NULL,
        action TEXT NOT NULL,
        payload_hash TEXT NOT NULL,
        user_id INTEGER REFERENCES users(id),
        actor TEXT NOT NULL,
        result TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) STRICT""")

def grams(value):
    if type(value) not in (int,float):
        raise ValueError("Numeric quantity required")
    try:
        q=Decimal(str(value))*1000
        if not q.is_finite() or abs(q)>1000000000 or q!=q.to_integral_value():
            raise ValueError("Quantity must be expressed to whole grams")
        return int(q)
    except InvalidOperation as exc:
        raise ValueError("Invalid quantity") from exc

def portions(value):
    if type(value) is not int or not 1<=value<=2000:
        raise ValueError("Invalid portion count")
    return value

def read_state(db,key,default):
    row=db.execute("SELECT value,revision FROM state WHERE key=?",(key,)).fetchone()
    return (json.loads(row[0]),row[1]) if row else (default,0)

def write_state(db,key,state,revision):
    value=json.dumps(state,ensure_ascii=False,allow_nan=False)
    validate(key,value)
    rev=revision+1
    db.execute("INSERT INTO state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,revision=excluded.revision",(key,value,rev))
    db.execute("INSERT INTO state_audit(key,revision) VALUES(?,?)",(key,rev))
    return {"value":value,"revision":rev}

def balance(stock,key):
    return sum(grams(m["delta"]) for m in stock["moves"] if m["key"]==key)

def movement(stock,key,delta,kind,ref,at,actor):
    if not delta or balance(stock,key)+delta<0:
        raise ValueError("Invalid movement or insufficient stock")
    stock["moves"].append({"key":key,"delta":delta/1000,"type":kind,"ref":ref,"at":at,"actor":actor})

def execute(db,action,data,principal):
    if not isinstance(data,dict):
        raise ValueError("Invalid command")
    rid=data.get("request_id")
    if not isinstance(rid,str) or not 8<=len(rid)<=100:
        raise ValueError("Invalid request ID")
    actor=principal["username"]
    uid=principal["id"]
    payload_hash=hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    old=db.execute("SELECT action,payload_hash,user_id,actor,result FROM business_commands WHERE request_id=?",(rid,)).fetchone()
    if old:
        if old[:4]!=(action,payload_hash,uid,actor):
            raise Conflict("Request ID reused")
        return json.loads(old[4])
    stock,srev=read_state(db,STOCK,{"moves":[],"orders":[],"plans":{}})
    kitchen,krev=read_state(db,KITCHEN,{"plan":None,"batches":{},"timerEnd":0})
    at=datetime.now(timezone.utc).isoformat()
    expected=data.get("expected")
    if type(expected) is not int or expected<0:
        raise ValueError("Expected revision required")
    if action=="publish":
        if expected!=krev or data.get("expected_stock")!=srev: raise Conflict("Revision conflict")
        plan=deepcopy(data["plan"])
        if not isinstance(plan,dict) or not isinstance(plan.get("id"),str) or not 1<=len(plan["id"])<=100: raise ValueError("Invalid plan")
        portions(plan["portions"])
        items=plan["items"]
        if not isinstance(items,list) or len(items)!=20: raise ValueError("20 slots required")
        current_catalog,_=read_state(db,CATALOG,{"ingredients":{}})
        ingredient_catalog=cooklang_native.catalog(current_catalog.get("ingredients",{}))
        for i,item in enumerate(items):
            if item["slot"]!=i: raise ValueError("Invalid slot")
            portions(item["servings"])
            if not all(isinstance(item["sources"].get(l),str) and item["sources"][l].strip() for l in ("fr","es")): raise ValueError("Sources required")
            if not item["ingredients"] or any(grams(x["q"])<=0 for x in item["ingredients"]): raise ValueError("Invalid ingredients")
            cooklang_native.validate_item(item,ingredient_catalog,plan.get("subrecipes",{}))
        if plan["id"] in stock.get("plans",{}) or (kitchen.get("plan") or {}).get("id")==plan["id"]: raise Conflict("Plan ID already used")
        if any(b.get("started_at") and not b.get("consumed_at") for b in kitchen.get("batches",{}).values() if b.get("planId")== (kitchen.get("plan") or {}).get("id")): raise Conflict("Unfinished production")
        archive_plan(db,plan)
        stock.setdefault("plans",{})[plan["id"]]=plan
        kitchen["plan"]=plan
        kitchen["timerEnd"]=0
        result={"stock":write_state(db,STOCK,stock,srev),"kitchen":write_state(db,KITCHEN,kitchen,krev)}
    elif action=="order":
        if expected!=srev: raise Conflict("Stock revision conflict")
        plan=kitchen.get("plan")
        if not plan or data["plan_id"]!=plan["id"]: raise ValueError("Active plan required")
        week=data["week"]
        if type(week) is not int or not 0<=week<4: raise ValueError("Invalid week")
        key=data["ingredient_id"]
        needed=0
        for item in plan["items"][week*5:week*5+5]:
            ref=plan["id"]+":"+str(item["slot"])
            if any(m.get("type")=="consumption" and m.get("ref")==ref for m in stock["moves"]): continue
            target=kitchen.get("batches",{}).get(ref,{}).get("target",plan["portions"])
            needed+=sum(int((Decimal(grams(x["q"]))*portions(target)/portions(item["servings"])).quantize(Decimal("1"),rounding=ROUND_HALF_UP)) for x in item["ingredients"] if x["key"]==key)
        pending=sum(max(0,grams(o["ordered"])-grams(o["received"])) for o in stock["orders"] if o["key"]==key and o["status"]=="open")
        net=max(0,needed-balance(stock,key)-pending)
        if not net: raise Conflict("No outstanding requirement")
        row=db.execute("SELECT value FROM state WHERE key='lf-demo-prices-v04'").fetchone()
        if not row: raise ValueError("Import supplier prices first")
        offers=[]
        for o in csv.DictReader(io.StringIO(row[0]),delimiter=";"):
            if o["ingredient_id"]!=key or o["date"]!=data["price_date"]: continue
            pack=grams(float(o["pack_kg"]))
            cents=int((Decimal(o["pack_price_cad"])*100).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
            if pack<=0 or cents<=0: continue
            packs=(net+pack-1)//pack
            offers.append((packs*cents,packs*pack,o["supplier"],pack,cents,packs))
        if not offers: raise ValueError("No supplier offer")
        total,ordered,supplier,pack,cents,packs=min(offers)
        stock["orders"].append({"id":rid,"key":key,"supplier":supplier,"planId":plan["id"],"week":week,"priceDate":data["price_date"],"packKg":pack/1000,"packPrice":cents/100,"packs":packs,"ordered":ordered/1000,"received":0,"total":total/100,"status":"open","receipts":[],"actor":actor})
        result=write_state(db,STOCK,stock,srev)
    elif action=="receipt":
        if expected!=srev: raise Conflict("Stock revision conflict")
        if not receipt(stock,data["order_id"],data["amount"],data["close"],rid): raise Conflict("Legacy receipt ID already used")
        order=next(o for o in stock["orders"] if o["id"]==data["order_id"])
        order["receipts"][-1]["actor"]=actor
        if data["amount"]: stock["moves"][-1]["actor"]=actor
        result=write_state(db,STOCK,stock,srev)
    elif action=="adjust":
        if expected!=srev: raise Conflict("Stock revision conflict")
        catalog,_=read_state(db,CATALOG,{"ingredients":{}})
        key=data["ingredient_id"]
        if not isinstance(key,str) or key not in BASE_INGREDIENTS|set(catalog.get("ingredients",{})):
            raise ValueError("Unknown ingredient")
        if cooklang_native.catalog_dimension(cooklang_native.catalog(catalog.get("ingredients",{}))[key])!="mass": raise ValueError("Operational stock currently supports mass only")
        q=grams(data["amount"])
        reason=data.get("reason")
        kind=data.get("kind")
        if q<=0 or kind not in ("opening","adjustment","loss") or not isinstance(reason,str) or not 1<=len(reason.strip())<=200:
            raise ValueError("Invalid adjustment")
        movement(stock,key,-q if kind=="loss" else q,kind,rid,at,actor)
        stock["moves"][-1]["reason"]=reason.strip()
        result=write_state(db,STOCK,stock,srev)
    elif action in ("start","close","consume"):
        plan=kitchen.get("plan")
        slot=data.get("slot")
        if not plan or data.get("plan_id")!=plan["id"] or type(slot) is not int or not 0<=slot<len(plan["items"]):
            raise ValueError("Active plan and valid slot required")
        item=plan["items"][slot]
        ref=plan["id"]+":"+str(slot)
        batches=kitchen.setdefault("batches",{})
        b=batches.get(ref)
        if action=="start":
            if expected!=krev: raise Conflict("Kitchen revision conflict")
            if b and (b.get("started_at") or b.get("finished")): raise Conflict("Batch already started")
            b={"planId":plan["id"],"slot":slot,"recipeId":item["id"],"target":portions(data["target"]),"checked":[],"step":0,"completedSteps":0,"actual":None,"finished":False,"started_at":at,"started_by":actor}
            batches[ref]=b
            result=write_state(db,KITCHEN,kitchen,krev)
        elif action=="close":
            if expected!=krev: raise Conflict("Kitchen revision conflict")
            if not b or not b.get("started_at") or b.get("finished"): raise Conflict("Batch not open")
            b["actual"]=portions(data["actual"])
            b["finished"]=True
            b["closed_at"]=at
            b["closed_by"]=actor
            result=write_state(db,KITCHEN,kitchen,krev)
        else:
            if expected!=srev or type(data.get("expected_kitchen")) is not int or data["expected_kitchen"]!=krev:
                raise Conflict("Stock or kitchen revision conflict")
            if not b or not b.get("finished"): raise ValueError("Closed batch required")
            if b.get("consumed_at") or any(m.get("type")=="consumption" and m.get("ref")==ref for m in stock["moves"]):
                raise Conflict("Batch already consumed")
            target=portions(b["target"])
            servings=portions(item["servings"])
            amounts={}
            for ingredient in item["ingredients"]:
                key=ingredient["key"]
                q=grams(ingredient["q"])
                if q<=0: raise ValueError("Invalid recipe quantity")
                amounts[key]=amounts.get(key,0)+q
            if not amounts: raise ValueError("Empty ingredient list")
            for key,q in amounts.items():
                required=int((Decimal(q)*target/servings).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
                if required: movement(stock,key,-required,"consumption",ref,at,actor)
            b["consumed_at"]=at
            b["consumed_by"]=actor
            result={"stock":write_state(db,STOCK,stock,srev),"kitchen":write_state(db,KITCHEN,kitchen,krev)}
    else:
        raise ValueError("Unknown command")
    db.execute("INSERT INTO business_commands(request_id,action,payload_hash,user_id,actor,result) VALUES(?,?,?,?,?,?)",(rid,action,payload_hash,uid,actor,json.dumps(result,ensure_ascii=False)))
    return result
