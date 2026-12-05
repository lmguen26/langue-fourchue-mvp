"""Cooklang-rs adapter; LF catalog identity and unit policy are separate from parsing."""
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import unicodedata
import re
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent.parent/"data"/"catalog.json"
UNITS={"kg":("mass",1000,"g"),"g":("mass",1,"g"),"l":("volume",1000,"ml"),"ml":("volume",1,"ml"),"":("count",1,"each"),"each":("count",1,"each"),"unit":("count",1,"each"),"un":("count",1,"each")}
def norm(value):
    return unicodedata.normalize("NFC",value).strip().casefold()

def catalog(extra=None):
    base=json.loads(BASE.read_text(encoding="utf-8"))["ingredients"]
    return {**base,**(extra or {})}

def catalog_dimension(item):
    unit=item.get("unit","kg")
    if not isinstance(unit,str) or norm(unit) not in UNITS: raise ValueError("Unsupported catalog unit")
    return UNITS[norm(unit)][0]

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

def parse(source,language,ingredients,allow_references=False):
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
    references={}
    for step in recipe.steps:
        occurrences=[]
        for ing in step.ingredients:
            ref=None
            if ing.recipe_reference is not None:
                if not allow_references: raise ValueError("Subrecipe library required")
                ref=re.fullmatch(r"(?:\./)?(REC-[A-Za-z0-9-]+)",ing.recipe_reference)
                if not ref: raise ValueError("Only stable REC identifiers are allowed for subrecipes")
            key=ref.group(1) if ref else aliases.get(norm(ing.name))
            if key is None: raise ValueError("Unknown ingredient: "+ing.name)
            q=ing.quantity
            unit=norm(q.unit or "") if q else ""
            if not q or type(q.value) not in (int,float) or unit not in UNITS:
                raise ValueError("Unresolved quantity or unit: "+ing.name)
            dimension,factor,canonical=UNITS[unit]
            if not ref and "unit" in ingredients[key] and dimension!=catalog_dimension(ingredients[key]):
                raise ValueError("Quantity dimension differs from catalog: "+key)
            try: amount=Decimal(str(q.value))*factor
            except InvalidOperation as exc: raise ValueError("Invalid quantity") from exc
            if not amount.is_finite() or amount<=0 or amount>1000000000 or amount!=amount.to_integral_value():
                raise ValueError("Quantity must be a positive whole base unit")
            k=(key,dimension,canonical)
            target=references if ref else totals
            target[k]=target.get(k,0)+int(amount)
            occurrences.append({"key":key,"name":ing.name,"dimension":dimension,"unit":canonical,"amount":int(amount),"kind":"recipe" if ref else "ingredient"})
        steps.append({"text":step.text,"ingredients":occurrences,"equipment":[x.name for x in step.cookware],"timers":[{"name":x.name,"duration":x.quantity.text if x.quantity else None} for x in step.timers]})
    if not totals and not references: raise ValueError("No quantified ingredients")
    if len({k[0] for k in totals})!=len(totals): raise ValueError("Mixed dimensions for one ingredient")
    yield_spec=None
    if "yield_amount" in meta or "yield_unit" in meta:
        unit=norm(meta.get("yield_unit",""))
        if unit not in UNITS or not meta.get("yield_amount"): raise ValueError("Explicit yield required")
        dimension,factor,canonical=UNITS[unit]
        try: amount=Decimal(meta["yield_amount"])*factor
        except InvalidOperation as exc: raise ValueError("Invalid yield") from exc
        if not amount.is_finite() or amount<=0 or amount>1000000000 or amount!=amount.to_integral_value(): raise ValueError("Invalid yield")
        yield_spec={"dimension":dimension,"unit":canonical,"amount":int(amount)}
    return {"id":meta["recipe_id"],"title":meta["title"],"servings":servings,"language":language,"totals":[{"key":k,"dimension":d,"unit":u,"amount":v} for (k,d,u),v in sorted(totals.items())],"references":[{"key":k,"dimension":d,"unit":u,"amount":v} for (k,d,u),v in sorted(references.items())],"yield":yield_spec,"steps":steps}

def pair(sources,ingredients,allow_references=False):
    fr=parse(sources["fr"],"fr",ingredients,allow_references)
    es=parse(sources["es"],"es",ingredients,allow_references)
    for field in ("id","servings","totals","references","yield"):
        if fr[field]!=es[field]: raise ValueError("FR/ES mismatch: "+field)
    return {"fr":fr,"es":es}

def validate_item(item,ingredients,library=None):
    parsed,expanded,dependencies=expand(item["sources"],ingredients,library or {})
    fr,es=parsed["fr"],parsed["es"]
    if item["id"]!=fr["id"] or item["servings"]!=fr["servings"]:
        raise ValueError("Plan identity or yield differs from sources")
    expected={}
    for x in expanded:
        if x["dimension"]!="mass" or catalog_dimension(ingredients[x["key"]])!="mass": raise ValueError("Operational stock currently supports mass only")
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
    item["subrecipe_versions"]=dependencies
    return item

def expand(sources,ingredients,library):
    """Expand canonical ./REC-ID references using explicit output yields.
    Only documents in the supplied frozen library are resolved, never paths.
    Fraction arithmetic avoids per-edge rounding; base quantities must be integral.
    """
    if not isinstance(library,dict) or len(library)>100: raise ValueError("Invalid subrecipe library")
    cache={}
    dependencies={}
    def visit(doc,stack):
        parsed=pair(doc,ingredients,True)
        fr=parsed["fr"]
        rid=fr["id"]
        if rid in stack: raise ValueError("Circular recipe dependency: "+" -> ".join(stack+[rid]))
        if len(stack)>=16: raise ValueError("Recipe dependency depth exceeded")
        totals={(x["key"],x["dimension"],x["unit"]):Fraction(x["amount"]) for x in fr["totals"]}
        for ref in fr["references"]:
            child=ref["key"]
            if child in stack+[rid]: raise ValueError("Circular recipe dependency: "+" -> ".join(stack+[rid,child]))
            if child not in library: raise ValueError("Missing subrecipe: "+child)
            if child not in cache:
                child_doc=library[child]
                cp,ct=visit(child_doc,stack+[rid])
                if cp["fr"]["id"]!=child: raise ValueError("Subrecipe identifier mismatch")
                cache[child]=(cp,ct)
                dependencies[child]={"sources":child_doc,"index":cp}
            cp,ct=cache[child]
            y=cp["fr"]["yield"]
            if not y or (y["dimension"],y["unit"])!=(ref["dimension"],ref["unit"]): raise ValueError("Incompatible subrecipe yield: "+child)
            factor=Fraction(ref["amount"],y["amount"])
            for k,v in ct.items(): totals[k]=totals.get(k,Fraction(0))+v*factor
        return parsed,totals
    parsed,totals=visit(sources,[])
    if len({k[0] for k in totals})!=len(totals): raise ValueError("Mixed dimensions for one ingredient")
    out=[]
    for (k,d,u),v in sorted(totals.items()):
        if v.denominator!=1 or not 0<v<=1000000000: raise ValueError("Expanded quantity must be an exact positive base unit")
        out.append({"key":k,"dimension":d,"unit":u,"amount":int(v)})
    if not out: raise ValueError("No expanded ingredients")
    return parsed,out,dependencies
