import json
from pathlib import Path
from collections import defaultdict
def plan(data, series=0, portions=100):
    if series not in (0,1) or portions <= 0: raise ValueError("Invalid inputs")
    ingredients=data["ingredients"]
    def cost(r): return sum(q*ingredients[k]["prices"][series] for k,q in r["ingredients"].items())/r["servings"]
    menu=[]
    for i in range(20):
        day=i//5*7+i%5
        candidates=[]
        for r in data["recipes"]:
            hits=[d for d,x in menu if x and x["id"]==r["id"] and day-d<28]
            if len(hits)<r["max28"] and all(day-d>=r["minDays"] for d in hits) and (not menu or not menu[-1][1] or menu[-1][1]["protein"]!=r["protein"]):
                candidates.append(r)
        menu.append((day,min(candidates,key=lambda r:(cost(r),r["id"])) if candidates else None))
    needs=defaultdict(float)
    for _,r in menu[:5]:
        if r:
            for k,q in r["ingredients"].items(): needs[k]+=q*portions/r["servings"]
    return menu, sum(cost(r)*portions for _,r in menu if r), dict(needs)
