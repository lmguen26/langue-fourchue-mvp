const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const { mkdtempSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const path = require("node:path");
const { randomBytes } = require("node:crypto");
const password = randomBytes(24).toString("hex");
const dir = mkdtempSync(path.join(tmpdir(),"lf-operations-"));
const db = path.join(dir,"test.sqlite");
const python = process.env.PYTHON || "python";
const fixture = [
 "import sys",
 "sys.path.insert(0,'backend')",
 "from server import Store,handler,ThreadingHTTPServer",
 "from auth import create",
 "from contextlib import closing",
 "import os",
 "store=Store(sys.argv[1])",
 "with closing(store.connect()) as conn, conn:",
 "    create(conn,'ci-manager',os.environ['LF_TEST_PASSWORD'],'manager')",
 "httpd=ThreadingHTTPServer(('127.0.0.1',0),handler(store,None))",
 "print(httpd.server_port,flush=True)",
 "httpd.serve_forever()"
].join("\n");
const server=spawn(python,["-u","-c",fixture,db],{env:{...process.env,LF_TEST_PASSWORD:password},stdio:["ignore","pipe","pipe"]});
let stderr="";
server.stderr.on("data",d=>stderr+=d);
function port(){
 return new Promise((resolve,reject)=>{
  let buf="";
  const timer=setTimeout(()=>reject(Error("Fixture startup timeout")),15000);
  server.once("error",e=>{clearTimeout(timer);reject(e)});
  server.once("exit",code=>{clearTimeout(timer);reject(Error("Fixture exited "+code))});
  server.stdout.on("data",chunk=>{buf+=chunk;const m=buf.match(/^(\d+)\r?\n/);if(m){clearTimeout(timer);resolve(Number(m[1]))}});
 });
}
(async()=>{
 let browser;
 try{
  const base="http://127.0.0.1:"+await port();
  browser=await chromium.launch({headless:true});
  const page=await browser.newPage();
  page.setDefaultTimeout(15000);
  const errors=[];page.on("pageerror",e=>errors.push(e.message));
  const field=id=>page.locator("#"+id);
  const waitText=async(id,text)=>page.waitForFunction(([id,text])=>document.getElementById(id).textContent.includes(text),[id,text]);
  const step=async(id,text="Transaction confirmée")=>{await field(id).click();await waitText("status",text)};
  let token;
  const login=async(name)=>{await field("username").fill(name);await field("password").fill(password);const response=page.waitForResponse(r=>r.url()===base+"/api/auth/login"&&r.request().method()==="POST");await page.locator("#loginForm button").click();const r=await response;assert.equal(r.status(),200);token=(await r.json()).token;await waitText("status","Connecté");assert.equal(await field("workspace").isVisible(),true)};
  const logout=async()=>{await step("logout","Déconnecté");assert.equal(await field("workspace").isVisible(),false);assert.equal(await field("instructions").textContent(),"");assert.equal((await page.request.get(base+"/api/kitchen",{headers:{Authorization:"Bearer "+token}})).status(),401)};
  const createUser=async(name,role)=>{await field("newUser").fill(name);await field("newPassword").fill(password);await field("role").selectOption(role);await page.locator("#userForm button").click();await waitText("users",name);await waitText("status","Compte créé")};
  await page.goto(base);
  await login("ci-manager");
  await createUser("ci-chef","chef");
  await createUser("ci-cook","cook");
  await field("prices").setInputFiles({name:"prices.csv",mimeType:"text/csv",buffer:Buffer.from("date;supplier;ingredient_id;pack_kg;pack_price_cad\n2026-12-01;A;rice;10;12\n2026-12-01;B;rice;25;32\n")});
  await step("importPrices","Prix importés");
  const plan={id:"ci-plan",portions:100,items:Array.from({length:20},(_,i)=>({slot:i,id:"REC-001",fr:"Riz",es:"Arroz",servings:100,ingredients:[{key:"rice",q:5}],steps:{fr:["Cuire"],es:["Cocer"]},sources:{fr:"---\ntitle: Riz\nservings: 100\nrecipe_id: REC-001\nlanguage: fr\n---\n\nCuire @Riz{5%kg}.",es:"---\ntitle: Arroz\nservings: 100\nrecipe_id: REC-001\nlanguage: es\n---\n\nCocer @Arroz{5%kg}."}}))};
  await field("sourceFr").fill(plan.items[0].sources.fr);
  await field("sourceEs").fill(plan.items[0].sources.es);
  await step("validateRecipe","Sources validées");
  await waitText("recipeResult","rice : 5000 g");
  await field("planFile").setInputFiles({name:"plan.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(plan))});
  await step("publish");await waitText("planInfo","ci-plan");
  await logout();await login("ci-chef");
  assert.equal(await field("admin").isVisible(),false);
  await field("ingredient").fill("rice");await field("priceDate").fill("2026-12-01");
  await step("order");await waitText("orderId","B");
  await field("received").fill("10");await step("receive");await waitText("balances","10.000 kg");
  await field("received").fill("15");await field("finishOrder").check();await step("receive");await waitText("balances","25.000 kg");
  await logout();await login("ci-cook");
  assert.equal(await field("admin").isVisible(),false);
  assert.equal(await field("stockPanel").isVisible(),false);
  assert.equal(await field("recipeValidation").isVisible(),false);
  assert.equal(await field("consume").isVisible(),false);
  const cookHeaders={Authorization:"Bearer "+token};
  assert.equal((await page.request.post(base+"/api/recipes/validate",{headers:cookHeaders,data:{sources:plan.items[0].sources}})).status(),403);
  assert.equal((await page.request.get(base+"/api/stock",{headers:cookHeaders})).status(),403);
  assert.equal((await page.request.post(base+"/api/batches/consume",{headers:cookHeaders,data:{}})).status(),403);
  await step("start");await waitText("batchInfo","En cours");
  await field("actual").fill("95");await step("close");await waitText("batchInfo","Clôturé");
  await logout();await login("ci-chef");
  await step("consume");await waitText("batchInfo","Consommé");await waitText("balances","20.000 kg");
  assert.equal(await field("consume").isDisabled(),true);
  await logout();await login("ci-manager");
  await field("audit").click();await waitText("auditLog","consume");
  const log=await field("auditLog").textContent();
  for(const expected of ["ci-manager · publish","ci-chef · order","ci-chef · receipt","ci-cook · start","ci-cook · close","ci-chef · consume"])assert.ok(log.includes(expected),expected);
  const headers={Authorization:"Bearer "+token};
  const state=await (await page.request.get(base+"/api/state",{headers})).json();
  const kitchen=JSON.parse(state["lf-v06-kitchen"].value),stock=JSON.parse(state["lf-v07-stock"].value);
  assert.equal(kitchen.batches["ci-plan:0"].actual,95);
  assert.equal(stock.orders.length,1);assert.equal(stock.orders[0].status,"closed");
  assert.equal(stock.orders[0].supplier,"B");
  assert.equal(stock.moves.reduce((sum,m)=>sum+m.delta,0),20);
  const overwrite=await page.request.post(base+"/api/state",{headers,data:{key:"lf-v07-stock",expected:state["lf-v07-stock"].revision,value:'{"moves":[],"orders":[]}'}});assert.equal(overwrite.status(),403);
  await logout();
  assert.equal((await page.request.get(base+"/api/state",{headers})).status(),401);
  assert.deepEqual(errors,[]);
  console.log("Operations E2E passed: three roles, plan, order, partial receipts, batch, consumption, audit, permissions");
 }finally{
  if(browser)await browser.close();
  if(server.exitCode===null){server.kill();await once(server,"exit")}
  rmSync(dir,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);console.error(stderr);process.exitCode=1});
