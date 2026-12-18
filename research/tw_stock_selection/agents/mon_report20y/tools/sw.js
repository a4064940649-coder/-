const { chromium } = require('/opt/node-tools/node_modules/playwright'); const url=require('url');
(async()=>{const b=await chromium.launch();
for(const f of process.argv.slice(2)){const ctx=await b.newContext({viewport:{width:390,height:844},deviceScaleFactor:1});const pg=await ctx.newPage();
await pg.route('**/*',r=>{const u=r.request().url(); (u.startsWith('file:')||u.startsWith('data:'))?r.continue():r.abort();});
await pg.goto(url.pathToFileURL(f).href,{waitUntil:'load'});const sw=await pg.evaluate(()=>document.documentElement.scrollWidth);
const wide=await pg.evaluate(()=>{const o=[];document.querySelectorAll('body *').forEach(e=>{const r=e.getBoundingClientRect();if(r.right>400&&o.length<3&&getComputedStyle(e).position!=='fixed')o.push(e.tagName+'.'+e.className+' '+Math.round(r.right))});return o});
console.log(f.split('/').slice(-2).join('/'),sw,JSON.stringify(wide));await ctx.close();}
await b.close();})();
