"""Cooklang-rs adapter; LF catalog identity and unit policy are separate from parsing."""
from decimal import Decimal, InvalidOperation
import unicodedata
import re
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent.parent/"data"/"catalog.json"
UNITS={"kg":("mass",1000,"g"),"g":("mass",1,"g"),"l":("volume",1000,"ml"),"ml":("volume",1,"ml"),"":("count",1,"each"),"each":("count",1,"each"),"unit":("count",1,"each")}
def norm(value):
    return unicodedata.normalize("NFC",value).strip().casefold()

def catalog(extra=None):
    base=json.loads(BASE.read_text(encoding="utf-8"))["ingredients"]
    return {**base,**(extra or {})}

def metadata(source):
    # LF's existing scalar YAML profile; recipe grammar delegated to cooklang-rs.
    lines=source.splitlines()
    if not lines or lines[0].strip()!="---": raise ValueError("LF metadata required")
    out={}
    for i,line in enumerate(lines[1:],1):
        if line.strip()=="---": return out,"\n".join(lines[i+1:])
        key,sep,val=line.partition(":")
        if not sep or not key.strip() or key.strip() in out: raise ValueError("Invalid LF metadata")
        out[key.strip()]=val.strip()
    raise ValueError("Unclosed metadata")

def parse(source,language,ingredients):
    if language not in ("fr","es") or not isinstance(source,str) or not 1<=len(source)<=200000:
        raise ValueError("Invalid source")
    try: import cooklang
    except ImportError as exc: raise RuntimeError("Install backend/requirements.txt before publishing Cooklang plans") from exc
    meta,body=metadata(source)
    if meta.get("language")!=language or not re.fullmatch(r"REC-[A-Za-z0-9-]+",meta.get("recipe_id","")) or not meta.get("title"):
        raise ValueError("Invalid recipe identity")
    try: servings=int(meta["servings"])
    except (KeyError,ValueError): raise ValueError("Invalid servings")
    if not 1<=servings<=2000: raise ValueError("Invalid servings")
    aliases={}
    for key,item in ingredients.items():
        name=item.get(language)
        if not isinstance(name,str) or not name.strip(): continue
        label=norm(name)
        if label in aliases and aliases[label]!=key: raise ValueError("Ambiguous ingredient name")
        aliases[label]=key
    try: recipe=cooklang.parse(body)
    except Exception as exc: raise ValueError("Cooklang parse failed") from exc
    totals={}
    steps=[]
    for step in recipe.steps:
        occurrences=[]
        for ing in step.ingredients:
            key=aliases.get(norm(ing.name))
            if key is None: raise ValueError("Unknown ingredient: "+ing.name)
            q=ing.quantity
            unit=norm(q.unit or "") if q else ""
            if not q or type(q.value) not in (int,float) or unit not in UNITS:
                raise ValueError("Unresolved quantity or unit: "+ing.name)
            dimension,factor,canonical=UNITS[unit]
            try: amount=Decimal(str(q.value))*factor
            except InvalidOperation as exc: raise ValueError("Invalid quantity") from exc
            if not amount.is_finite() or amount<=0 or amount>1000000000 or amount!=amount.to_integral_value():
                raise ValueError("Quantity must be a positive whole base unit")
            k=(key,dimension,canonical)
            totals[k]=totals.get(k,0)+int(amount)
            occurrences.append({"key":key,"name":ing.name,"dimension":dimension,"unit":canonical,"amount":int(amount)})
        steps.append({"text":step.text,"ingredients":occurrences,"equipment":[x.name for x in step.cookware],"timers":[{"name":x.name,"duration":x.quantity.text if x.quantity else None} for x in step.timers]})
    if not totals: raise ValueError("No quantified ingredients")
    if len({k[0] for k in totals})!=len(totals): raise ValueError("Mixed dimensions for one ingredient")
    return {"id":meta["recipe_id"],"title":meta["title"],"servings":servings,"language":language,"totals":[{"key":k,"dimension":d,"unit":u,"amount":v} for (k,d,u),v in sorted(totals.items())],"steps":steps}

def pair(sources,ingredients):
    fr=parse(sources["fr"],"fr",ingredients)
    es=parse(sources["es"],"es",ingredients)
    for field in ("id","servings","totals"):
        if fr[field]!=es[field]: raise ValueError("FR/ES mismatch: "+field)
    return {"fr":fr,"es":es}

def validate_item(item,ingredients):
    parsed=pair(item["sources"],ingredients)
    fr,es=parsed["fr"],parsed["es"]
    if item["id"]!=fr["id"] or item["servings"]!=fr["servings"]:
        raise ValueError("Plan identity or yield differs from sources")
    expected={}
    for x in fr["totals"]:
        if x["dimension"]!="mass": raise ValueError("Operational stock currently supports mass only")
        expected[x["key"]]=x["amount"]
    actual={}
    for x in item["ingredients"]:
        q=Decimal(str(x["q"]))*1000
        if not q.is_finite() or q<=0 or q!=q.to_integral_value(): raise ValueError("Invalid planned amount")
        actual[x["key"]]=actual.get(x["key"],0)+int(q)
    if actual!=expected: raise ValueError("Plan quantities differ from Cooklang")
    item["ingredients"]=[{"key":k,"q":v/1000,"fr":ingredients[k]["fr"],"es":ingredients[k]["es"]} for k,v in sorted(expected.items())]
    item["fr"],item["es"]=fr["title"],es["title"]
    item["steps"]={l:[x["text"] for x in parsed[l]["steps"]] for l in ("fr","es")}
    item["cooklang_index"]=parsed
    return item
