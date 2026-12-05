const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('index.html','utf8');
for(const m of html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g))new vm.Script(m[1]);
new vm.Script(fs.readFileSync('catalog-editor.js','utf8'));
const start=html.indexOf('function parseCook('),end=html.indexOf('function menuText(',start);
const context=vm.createContext({I:JSON.parse(fs.readFileSync('data/catalog.json','utf8')).ingredients});
vm.runInContext(html.slice(start,end),context);
const data=JSON.parse(fs.readFileSync('data/catalog.json','utf8'));
for(const r of data.recipes){
const a=fs.readFileSync('cookbook/fr/'+r.id+'.cook','utf8'),b=fs.readFileSync('cookbook/es/'+r.id+'.cook','utf8');
const parsed=context.pair(r,a,b);
assert.equal(parsed.servings,r.servings);
assert.deepEqual(JSON.parse(JSON.stringify(parsed.ingredients)),r.ingredients);
const grams=a.replace(/(\d+)%kg/g,(_,x)=>Number(x)*1000+'%g');
assert.deepEqual(JSON.parse(JSON.stringify(context.parseCook(grams,r,'fr').ingredients)),r.ingredients);
}
assert.throws(()=>context.parseCook('bad',data.recipes[0],'fr'));
console.log('20 bilingual recipe pairs, mass conversions and JS syntax passed');
