"""Server-side receipt command on the existing stock envelope."""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
import json

def receipt(stock, order_id, amount, close, request_id):
    if not isinstance(request_id,str) or not 8<=len(request_id)<=100 or type(close) is not bool: raise ValueError("Invalid command")
    if type(amount) not in (int,float): raise ValueError("Invalid quantity")
    try: q=Decimal(str(amount))
    except InvalidOperation: raise ValueError("Invalid quantity")
    if not q.is_finite() or q<0 or q>1000000 or q!=q.quantize(Decimal(".001")) or (q==0 and not close): raise ValueError("Invalid quantity")
    for o in stock["orders"]:
        for old in o.get("receipts",[]):
            if old.get("request_id")==request_id:
                if o["id"]!=order_id or Decimal(str(old["amount"]))!=q or old.get("requested_close")!=close: raise ValueError("Command ID reused")
                return False
    o=next((o for o in stock["orders"] if o["id"]==order_id),None)
    if not o or o["status"]!="open": raise ValueError("Order not open")
    at=datetime.now(timezone.utc).isoformat()
    received=Decimal(str(o["received"]))+q
    o["received"]=float(received)
    if close or received>=Decimal(str(o["ordered"])): o["status"]="closed"
    if q: stock["moves"].append({"key":o["key"],"delta":float(q),"type":"receipt","ref":order_id,"at":at,"request_id":request_id})
    o.setdefault("receipts",[]).append({"at":at,"amount":float(q),"closed":o["status"]=="closed","request_id":request_id,"requested_close":close})
    return True
