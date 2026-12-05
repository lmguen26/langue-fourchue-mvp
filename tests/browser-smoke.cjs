const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
const browser=await chromium.launch({headless:true});
try{
 const page=await browser.newPage();
 page.setDefaultTimeout(60000);
 const errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 page.on('dialog',d=>d.accept());
 await page.goto('http://127.0.0.1:8765/');
 await page.waitForFunction(()=>document.querySelector('#cookstatus').textContent.includes('20 recettes Cooklang validées'),{},{timeout:90000});
 await page.locator('#edRecipe').selectOption('REC-001');
 assert.match(await page.locator('#edSourceFr').inputValue(),/recipe_id: REC-001/);
 assert.match(await page.locator('#edSourceEs').inputValue(),/language: es/);
 await page.locator('#sqlToken').fill('lf-ci-only-token-012345678901234567890123456789');
 await page.locator('#sqlConnect').click();
 await page.waitForFunction(()=>document.querySelector('#sqlStatus').textContent.includes('Base vide'));
 await page.locator('#sqlImport').click();
 await page.waitForFunction(()=>document.querySelector('#sqlStatus').textContent.includes('Initialisation atomique confirmée'));
 await page.locator('#sqlAdmin').click();
 await page.waitForFunction(()=>document.querySelector('#sqlAdminResult').textContent.includes('"integrity": true'));
 const response=await page.request.get('http://127.0.0.1:8765/api/state',{headers:{Authorization:'Bearer lf-ci-only-token-012345678901234567890123456789'}});
 assert.equal(response.status(),200);
 assert.equal(Object.keys(await response.json()).length,6);
 assert.deepEqual(errors,[]);
 console.log('Browser smoke: recipes, editor, SQLite initialization and diagnostics passed');
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
