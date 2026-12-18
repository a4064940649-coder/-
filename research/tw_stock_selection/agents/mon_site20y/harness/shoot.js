const { chromium } = require('/opt/node22/lib/node_modules/playwright');
(async () => {
  const b = await chromium.launch();
  const out = {};
  for (const [page_, tag] of [['page_draft_with.html','draft'],['page_draft_without.html','draft_nolongrun'],['page_orig_without.html','orig']]) {
    for (const [w, h, dev] of [[1280, 900, 'desktop'], [375, 812, 'mobile']]) {
      const ctx = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, offline: true });
      const p = await ctx.newPage(); const errs = []; const reqs = [];
      p.on('pageerror', e => errs.push('pageerror:' + e.message)); p.on('console', m => { if (m.type() === 'error') errs.push('console:' + m.text()); });
      p.on('request', r => { if (!r.url().startsWith('file://')) reqs.push(r.url()); });
      await p.goto('file://' + __dirname + '/' + page_); await p.waitForTimeout(300);
      const info = await p.evaluate(() => {
        const q = (s) => Array.from(document.querySelectorAll(s));
        const lr = q('[data-draw="lr"]').map(e => e.textContent);
        const body = document.querySelector('.st-lr-body'), emp = document.querySelector('.st-lr-empty');
        const over = q('#longrun *, #risk *').filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.right > window.innerWidth + 1 && !e.closest('.tw'); }).map(e => e.tagName + '.' + e.className).slice(0, 10);
        return { errs: window.__errs, scrollW: document.scrollingElement.scrollWidth, innerW: window.innerWidth, lrN: lr.length, lrDash: lr.filter(t => t === '—').length, lrVals: lr,
          bodyHidden: body ? body.hidden : null, emptyHidden: emp ? emp.hidden : null, segRows: q('[data-draw="lr-seg"] tr').map(tr => tr.innerText.replace(/\s+/g, ' ')), yrRows: q('[data-draw="lr-yr"] tr').length,
          yrLose: q('[data-draw="lr-yr"] tr.lr-lose').map(tr => tr.firstChild.textContent), overflowEls: over,
          riskDash: q('#risk [data-draw]').filter(e => e.textContent === '—').length, riskN: q('#risk [data-draw]').length,
          tw: q('#longrun .tw').map(e => [e.scrollWidth, e.clientWidth, getComputedStyle(e).overflowX]) };
      });
      info.pageErrs = errs; info.nonFileRequests = reqs;
      if (tag !== 'orig') {
        const lrEl = await p.$('#longrun'); if (lrEl) await lrEl.screenshot({ path: `shots/${tag}_${dev}_longrun.png` });
        if (tag === 'draft') { await p.evaluate(() => document.querySelectorAll('#longrun details').forEach(d => d.open = true)); await (await p.$('#longrun')).screenshot({ path: `shots/${tag}_${dev}_longrun_open.png` }); }
        const rk = await p.$('#risk'); if (rk) await rk.screenshot({ path: `shots/${tag}_${dev}_risk.png` });
        for (const id of ['perf','yearly']) { const e = await p.$('#' + id); if (e && tag==='draft') await e.screenshot({ path: `shots/${tag}_${dev}_${id}.png` }); }
        await p.screenshot({ path: `shots/${tag}_${dev}_full.png`, fullPage: true });
      }
      out[tag + '_' + dev] = info; await ctx.close();
    }
  }
  require('fs').writeFileSync('shoot_result.json', JSON.stringify(out, null, 1)); await b.close();
})();
