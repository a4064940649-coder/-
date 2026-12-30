#!/usr/bin/env python3
"""把「本月排名前 20」的新欄位加進頁面。只讀輸入的 index.html，寫到另一個檔；找不到原文就停。
python3 -I -B patch_page.py <現行 index.html> <輸出檔>          改三處：表格上方說明、表頭、畫表的那一段；新欄位放在名稱右邊，手機不用滑就看得到漲跌
沒有新欄位的舊資料也能用：新欄位顯示「—」。"""
import sys
CH = [
('''    <h2>本月排名前 20（季線上、依營收驚奇分數）</h2>
''', '''    <h2>本月排名前 20（季線上、依營收驚奇分數）</h2>
    <p class="note"><b>「到現在」兩欄是排名上的股票後來漲跌多少，不是策略績效：策略只買「入選」的，其他沒有買。只有一個月，不能當成規律。</b>價格是原始收盤價，沒有還原除權息，也沒有扣手續費、稅與滑價。<span data-draw="t20-days" data-source="top20"></span></p>
'''),
('<th class="l" data-field="名稱">名稱</th><th data-field="SURGE">營收驚奇分數</th><th data-field="前20日漲幅%">前 20 日漲幅 %</th><th data-field="距季線%">距季線 %</th><th data-field="收盤">收盤</th><th class="l" data-field="入選">入選</th></tr></thead>\n        <tbody data-draw="top20">',
 '<th class="l" data-field="名稱">名稱</th><th data-field="從進榜日收盤%">從進榜日收盤到現在</th><th data-field="從隔天開盤%">從隔天開盤到現在</th><th data-field="收盤">進榜日收盤</th><th data-field="隔天開盤">隔天開盤</th><th data-field="最新收盤">最新收盤</th><th class="l" data-field="入選">入選</th><th data-field="SURGE">營收驚奇分數</th><th data-field="前20日漲幅%">前 20 日漲幅 %</th><th data-field="距季線%">距季線 %</th><th class="l" data-field="漲跌備註">備註</th></tr></thead>\n        <tbody data-draw="top20">'),
('''    ['名次', '', (v) => fmt(v, 0)], ['代號', 'l'], ['名稱', 'l'], ['SURGE', '', (v) => fmt(v, 2)], ['前20日漲幅%', '', (v) => fmt(v, 1)], ['距季線%', '', (v) => fmt(v, 1)], ['收盤', '', (v) => fmt(v, 2)], ['入選', 'l']] },
    (tr, r) => { if (r['入選'] === '是') tr.className = 'pick'; }));
''', '''    ['名次', '', t20ref((v) => fmt(v, 0))], ['代號', 'l', (v) => v === '平均' ? '' : txt(v)], ['名稱', 'l'], ['從進榜日收盤%', '', t20chg], ['從隔天開盤%', '', t20chg],
    ['收盤', '', t20px], ['隔天開盤', '', t20px], ['最新收盤', '', t20px], ['入選', 'l', (v) => v || ''],
    ['SURGE', '', t20ref((v) => fmt(v, 2))], ['前20日漲幅%', '', t20ref((v) => fmt(v, 1))], ['距季線%', '', t20ref((v) => fmt(v, 1))],
    ['漲跌備註', 'l', (v, r) => [r['未還原'] ? '期間有除權息、減資或分割（' + r['未還原'] + '）' : '', v || ''].filter(Boolean).join('；')]] },
    (tr, r) => { if (r['列別'] === '對照') tr.className = 'cash'; else if (r['入選'] === '是') tr.className = 'pick'; }));
  dash.draw('t20-days', (el) => { const s = dash.data('top20'), r = s.status === 'ok' && s.data && s.data.length ? s.data[s.data.length - 1] : null; if (!r || !r['進榜日']) { el.textContent = ''; return; }
    const f = (d) => (+d.slice(5, 7)) + '/' + (+d.slice(8, 10)); el.textContent = '進榜日＝' + f(r['進榜日']) + '（出名單日；那時名單還沒出來，這個價買不到）；' + (r['隔天開盤日'] ? '隔天開盤＝' + f(r['隔天開盤日']) + '（實際下單日，最早能買的價）；最新收盤＝' + f(r['最新收盤日']) + '。' : '下單日還沒到，漲跌還沒開始算。'); });
'''),
("  dash.draw('top20', (tb) => fillTable(", '''  const t20ref = (f) => (v, r) => r['列別'] === '對照' ? '' : f(v), t20px = (v, r) => nv(v) === null && r['代號'] === '平均' ? '' : fmt(v, 2);
  const t20chg = (v, r, td) => { const n = nv(v); tone(td, n); return sPct(n, 1) + (n !== null && r['未還原'] ? '（未還原）' : ''); };
  dash.draw('top20', (tb) => fillTable('''),
]
if len(sys.argv) != 3: sys.exit(__doc__)
s = open(sys.argv[1], encoding='utf-8').read()
for a, b in CH:
    if s.count(a) != 1: sys.exit('停：頁面裡找不到（或不只一處）：' + a.strip()[:60])
    s = s.replace(a, b)
open(sys.argv[2], 'w', encoding='utf-8').write(s); print('改好', len(CH), '處')
