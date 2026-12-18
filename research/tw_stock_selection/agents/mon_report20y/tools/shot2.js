const { chromium } = require('/opt/node-tools/node_modules/playwright'); const url=require('url');
(async()=>{const b=await chromium.launch();const ctx=await b.newContext({viewport:{width:1280,height:900},deviceScaleFactor:1});const pg=await ctx.newPage();const errs=[];
pg.on('pageerror',e=>errs.push(e.message));
await pg.route('**/*',r=>{const u=r.request().url(); (u.startsWith('file:')||u.startsWith('data:'))?r.continue():r.abort();});
await pg.goto(url.pathToFileURL(process.argv[2]).href,{waitUntil:'load'});await pg.waitForTimeout(800);
const el=await pg.$('#nt'); await el.scrollIntoViewIfNeeded(); await el.screenshot({path:process.argv[3]});
console.log('errors',JSON.stringify(errs), (await pg.innerText('#nt')).includes('LONG-S42'));await b.close();})();
