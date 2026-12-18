const { chromium } = require('/opt/node-tools/node_modules/playwright');
const path=require('path'); const fs=require('fs'); const url=require('url');
const S=process.argv[2]; const out=path.join(S,'shots'); fs.mkdirSync(out,{recursive:true});
const files=['SURGE月營收驚奇_完整報告.html','SURGE月營收驚奇_完整報告_手機版.html','策略利潤圖.html','策略利潤圖_2008_2026.html'];
(async()=>{
 const b=await chromium.launch();
 for(const f of files){ for(const [name,vp] of [['desk',{width:1280,height:900}],['phone',{width:390,height:844}]]){
  const ctx=await b.newContext({viewport:vp,deviceScaleFactor:1}); const pg=await ctx.newPage(); const errs=[]; let blocked=0;
  pg.on('pageerror',e=>errs.push('pageerror: '+e.message)); pg.on('console',m=>{if(m.type()==='error')errs.push('console: '+m.text())});
  await pg.route('**/*',r=>{const u=r.request().url(); if(u.startsWith('file:')||u.startsWith('data:'))r.continue(); else {blocked++; r.abort();}});
  await pg.goto(url.pathToFileURL(path.join(S,'apply/xq_scripts',f)).href,{waitUntil:'load',timeout:60000});
  await pg.waitForTimeout(1500);
  const info=await pg.evaluate(()=>{const e=document.querySelector('#main20y'); const r=e?e.getBoundingClientRect():null;
    return {found:!!e, top:r&&Math.round(r.top+scrollY), h:r&&Math.round(r.height), sw:document.documentElement.scrollWidth, cw:document.documentElement.clientWidth,
      canvas:document.querySelectorAll('canvas,svg').length, tiles:((document.getElementById('tiles')||{}).innerText||'').slice(0,160), title:document.title}});
  await pg.screenshot({path:path.join(out,`${f}_${name}.png`)});
  const el=await pg.$('#main20y'); if(el){await el.scrollIntoViewIfNeeded(); await el.screenshot({path:path.join(out,`${f}_${name}_main20y.png`)});}
  console.log(f,name,JSON.stringify(info),'blocked_ext:',blocked,'errors:',JSON.stringify(errs));
  await ctx.close(); }}
 await b.close();
})();
