"""Transactional commands for LF stock and production, with integer gram arithmetic.

Legacy state remains the compatibility representation in this version.
All state and command-journal changes occur on the same SQLite connection.
"""
import json
import hashlib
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
    if action=="adjust":
        if expected!=srev: raise Conflict("Stock revision conflict")
        catalog,_=read_state(db,CATALOG,{"ingredients":{}})
        key=data["ingredient_id"]
        if not isinstance(key,str) or key not in BASE_INGREDIENTS|set(catalog.get("ingredients",{})):
            raise ValueError("Unknown ingredient")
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
