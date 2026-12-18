
window.__errs=[];
window.addEventListener('error',e=>window.__errs.push('window:'+e.message));
(function(){
 const DS=window.__DS, calcs={}, draws={}, ons=[];
 const get=(id)=>{ if(calcs[id]){ try{ const ins=calcs[id].inputs.map(i=>{const s=get(i); if(s.status!=='ok') throw 0; return s.data;}); return {status:'ok',data:calcs[id].fn(...ins),meta:[]}; }catch(e){ if(e!==0) window.__errs.push('calc '+id+': '+e.message); return {status:'missing'}; } }
   if(!(id in DS)) return {status:'missing'}; return {status:'ok',data:DS[id].rows,meta:DS[id].meta}; };
 window.dash={ colors:['#2563eb','#d97706','#6b7280','#059669','#dc2626','#7c3aed'], data:get,
   draw:(n,f)=>{draws[n]=f;}, calc:(n,o)=>{calcs[n]=o;}, onData:(f)=>{ons.push(f);} };
 window.__run=()=>{ ons.forEach((f,i)=>{try{f();}catch(e){window.__errs.push('onData#'+i+': '+e.message);}});
   document.querySelectorAll('[data-draw]').forEach(el=>{const n=el.getAttribute('data-draw'); if(!draws[n]){window.__errs.push('no draw fn: '+n);return;} try{draws[n](el);}catch(e){window.__errs.push('draw '+n+': '+e.message);}}); };
})();

// d3 替身（本機沒有 d3、不連網）：任何呼叫都回傳自己，只為讓其餘 script 能執行到底；圖表不會畫出來。
(function(){ const h={ get:(t,k)=>{ if(k===Symbol.toPrimitive) return ()=>0; if(k===Symbol.iterator) return function*(){}; if(k==='length') return 0; if(k==='__d3stub') return true; return P; }, apply:()=>P, construct:()=>P };
  const P=new Proxy(function(){},h); window.d3=P; })();
