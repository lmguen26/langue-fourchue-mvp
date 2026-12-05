"use strict";
const $=id=>document.getElementById(id);
let session=null,kitchen={},stock={},kr=0,sr=0,pr=0,busy=false,pending=null;
const privileged=()=>session&&["manager","chef"].includes(session.role);
const manager=()=>session&&session.role==="manager";
function status(s){$("status").textContent=s}
async function api(path,body){
 const headers={"Content-Type":"application/json"};
 if(session)headers.Authorization="Bearer "+session.token;
 const r=await fetch(path,{method:body===undefined?"GET":"POST",headers,...(body===undefined?{}:{body:JSON.stringify(body)})});
 const data=await r.json();
 if(!r.ok){const e=new Error(data.error||"HTTP "+r.status);e.status=r.status;throw e}
 return data;
}
function options(id,items){const el=$(id),old=el.value;el.replaceChildren();for(const [v,t] of items){const o=document.createElement("option");o.value=v;o.textContent=t;el.append(o)}if(items.some(x=>String(x[0])===old))el.value=old}
function renderBatch(){
 const p=kitchen.plan,i=Number($("slot").value),item=p?.items?.[i],b=p&&kitchen.batches?.[p.id+":"+i];
 $("planInfo").textContent=p?"Plan: "+p.id:"Aucun plan / Sin plan";
 $("instructions").textContent=item?[item.fr+" / "+item.es,...(item.ingredients||[]).map(x=>x.key+" · "+(x.q*(b?.target||p.portions)/item.servings).toFixed(3)+" kg"),"FR",...(item.steps?.fr||[]),"ES",...(item.steps?.es||[])].join("\n"):"";
 $("batchInfo").textContent=b?(b.consumed_at?"Consommé / Consumido":b.finished?"Clôturé / Cerrado":b.started_at?"En cours / En curso":"Prévu / Previsto"):"";
 $("start").disabled=!item||!!(b?.started_at||b?.finished);
 $("close").disabled=!b?.started_at||!!b.finished;
 $("consume").disabled=!privileged()||!b?.finished||!!b.consumed_at;
 $("consume").hidden=!privileged();
}
function render(){
 $("identity").textContent=session.username+" · "+session.role;
 $("recipeValidation").hidden=!privileged();$("stockPanel").hidden=!privileged();$("planPanel").hidden=!privileged();$("admin").hidden=!manager();
 const p=kitchen.plan;
 options("slot",(p?.items||[]).map((x,i)=>[i,(i+1)+" · "+(x.fr||x.id)+" / "+(x.es||x.id)]));
 if(p)$("target").value=p.portions;
 renderBatch();
 if(privileged()){
  const balances=new Map();for(const m of stock.moves||[])balances.set(m.key,(balances.get(m.key)||0)+Math.round(m.delta*1000));
  $("balances").textContent=[...balances].map(([k,g])=>k+": "+(g/1000).toFixed(3)+" kg").join("\n");
  options("ingredients",[...new Set(["chicken","beef","pork","lentils","fish","rice","veg",...balances.keys(),...(p?.items||[]).flatMap(x=>(x.ingredients||[]).map(y=>y.key))])].map(k=>[k,k]));
  options("orderId",(stock.orders||[]).filter(o=>o.status==="open").map(o=>[o.id,o.key+" · "+o.supplier+" · "+o.received+"/"+o.ordered+" kg"]));
 }
}
async function refresh(){
 const k=await api("/api/kitchen");kitchen=JSON.parse(k.value);kr=k.revision;
 if(privileged()){const s=await api("/api/stock");stock=JSON.parse(s.value);sr=s.revision}
 if(manager()){const rows=await api("/api/state");pr=rows["lf-demo-prices-v04"]?.revision||0;const users=await api("/api/admin/users");$("users").textContent=users.map(u=>u.username+" · "+u.role+" · "+(u.active?"actif":"inactif")).join("\n")}
 render();
}
function clearSession(){session=null;pending=null;kitchen={};stock={};kr=sr=pr=0;for(const form of document.querySelectorAll("form"))form.reset();for(const el of document.querySelectorAll("#workspace input,#workspace textarea")){if(el.type==="checkbox")el.checked=false;else el.value=""}for(const id of ["slot","ingredients","orderId"])$(id).replaceChildren();$("workspace").hidden=true;$("login").hidden=false;for(const id of ["identity","instructions","balances","users","auditLog","batchInfo","planInfo","recipeResult"])$(id).textContent="";}
function action(fn){return async e=>{e?.preventDefault();if(busy)return;busy=true;status("");try{await fn()}catch(err){if(err.status===401)clearSession();status(err.message)}finally{busy=false}}}
async function command(path,data){
 const signature=JSON.stringify([path,data]);
 if(pending&&pending.signature!==signature)throw Error("Réessayer la commande précédente avant une autre opération / Reintentar la operación anterior");
 if(!pending)pending={signature,body:{...data,request_id:crypto.randomUUID()}};
 try{await api(path,pending.body)}catch(e){if(e.status&&e.status<500)pending=null;throw e}
 pending=null;try{await refresh()}catch(e){throw Error("Transaction confirmée; actualisation requise / Transacción confirmada; actualizar: "+e.message)}status("Transaction confirmée / Transacción confirmada");
}
function qty(id){const v=$(id).value;if(v==="")throw Error("Quantité requise / Cantidad requerida");return Number(v)}
function batch(){if(!kitchen.plan)throw Error("Plan requis / Plan requerido");return {plan_id:kitchen.plan.id,slot:Number($("slot").value)}}
$("loginForm").onsubmit=action(async()=>{const password=$("password").value;$("password").value="";session=await api("/api/auth/login",{username:$("username").value,password});try{await refresh()}catch(e){clearSession();throw e}$("login").hidden=true;$("workspace").hidden=false;status("Connecté / Conectado")});
$("logout").onclick=action(async()=>{await api("/api/auth/logout",{});clearSession();status("Déconnecté / Desconectado")});
$("refresh").onclick=action(async()=>{if(pending)throw Error("Réessayer la commande précédente / Reintentar la operación anterior");await refresh();status("Données actualisées / Datos actualizados")});
$("slot").onchange=renderBatch;
$("start").onclick=action(()=>command("/api/batches/start",{...batch(),expected:kr,target:qty("target")}));
$("close").onclick=action(()=>command("/api/batches/close",{...batch(),expected:kr,actual:qty("actual")}));
$("consume").onclick=action(()=>command("/api/batches/consume",{...batch(),expected:sr,expected_kitchen:kr}));
$("adjust").onclick=action(()=>command("/api/stock/adjustments",{expected:sr,ingredient_id:$("ingredient").value,amount:qty("amount"),kind:$("kind").value,reason:$("reason").value}));
$("order").onclick=action(()=>command("/api/orders",{plan_id:batch().plan_id,expected:sr,week:Number($("week").value),ingredient_id:$("ingredient").value,price_date:$("priceDate").value}));
$("receive").onclick=action(()=>command("/api/receipts",{expected:sr,order_id:$("orderId").value,amount:qty("received"),close:$("finishOrder").checked}));
$("publish").onclick=action(async()=>{const file=$("planFile").files[0];if(!file)throw Error("Fichier requis / Archivo requerido");await command("/api/plans/publish",{expected:kr,expected_stock:sr,plan:JSON.parse(await file.text())})});
$("userForm").onsubmit=action(async()=>{const password=$("newPassword").value;$("newPassword").value="";await api("/api/admin/users",{username:$("newUser").value,password,role:$("role").value});await refresh();status("Compte créé / Usuario creado")});
$("importPrices").onclick=action(async()=>{const f=$("prices").files[0];if(!f)throw Error("CSV requis / CSV requerido");await api("/api/state",{key:"lf-demo-prices-v04",expected:pr,value:await f.text()});await refresh();status("Prix importés / Precios importados")});
$("audit").onclick=action(async()=>{$("auditLog").textContent=(await api("/api/audit")).map(r=>r.created_at+" · "+r.actor+" · "+r.action).join("\n")});

$("validateRecipe").onclick=action(async()=>{
 $("recipeResult").textContent="";
 const file=$("subrecipeFile").files[0];
 const data=await api("/api/recipes/validate",{sources:{fr:$("sourceFr").value,es:$("sourceEs").value},subrecipes:file?JSON.parse(await file.text()):{}});
 $("recipeResult").textContent=[data.parsed.fr.title+" / "+data.parsed.es.title,
 "Portions / Porciones: "+data.parsed.fr.servings,
 ...data.totals.map(x=>x.key+" : "+x.amount+" "+x.unit),
 "Sous-recettes / Subrecetas: "+data.dependencies.join(", "),
 data.operational_supported?"Compatible stock kg / Compatible inventario kg":"Analyse seulement / Solo análisis"].join("\n");
 status("Sources validées / Fuentes validadas");
});
