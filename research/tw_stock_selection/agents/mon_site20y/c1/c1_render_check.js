// MON C1 步驟 4：從 index.html 原文抽出 pctM、txt、lrOnly 三行，用它們對 longrun_v2.json 算出逐年表每格會顯示的字。
// 不是瀏覽器實測（沒有平台執行環境）；只驗證格式函式對新資料的輸出。node c1_render_check.js
const fs = require('fs');
const html = fs.readFileSync('/home/user/-/xq_scripts/site/index.html', 'utf8').split('\n');
const pick = (s) => { const l = html.filter((x) => x.trim().startsWith(s)); if (l.length !== 1) throw new Error('找不到唯一行 ' + s); return l[0]; };
eval([pick('const txt ='), pick('const pctM ='), pick('const lrOnly =')].join('\n').replace(/const /g, 'var '));
const out = {};
for (const [tag, f] of [['現行', '/home/user/-/xq_scripts/site/data/longrun.json'], ['v2', '/home/user/-/xq_scripts/site/draft_20y/longrun_v2.json']]) {
  const d = JSON.parse(fs.readFileSync(f, 'utf8')); const rows = lrOnly('逐年')(d.rows);
  const td = () => ({ classList: { add() {} } });
  const tab = rows.map((r) => [r['項目'], pctM(r['現行策略'], r, td()), pctM(r['凍結規則版'], r, td()), pctM(r['0050'], r, td()), txt(r['贏0050']), r['贏0050'] === '否' ? 'lr-lose' : '']);
  const lr = (item, field, fmt) => { const r = d.rows.find((x) => x['項目'] === item); const v = r ? r[field] : null; if (v === null || v === undefined || v === '') return '—'; return fmt === 'txt' ? String(v) : (+v < 0 ? '−' : '') + Math.abs(+v).toFixed(2) + '%'; };
  out[tag] = { 逐年列數: rows.length, 標灰年度: tab.filter((t) => t[5]).map((t) => t[0]), 凍結規則版欄顯示: [...new Set(tab.map((t) => t[2]))].slice(0, 5), 表: tab,
    風險提示_2008策略: lr('2008', '現行策略', 'p2'), 風險提示_2008_0050: lr('2008', '0050', 'p2'), 主數字: [lr('整體20年_嚴格版', '現行策略'), lr('整體20年_嚴格版', '策略最大回撤'), lr('整體20年_嚴格版', '贏0050', 'txt')],
    分段列: lrOnly('分段', ['2008～2018合併'])(d.rows).map((r) => r['項目']), 項目重複: d.rows.length - new Set(d.rows.map((r) => r['項目'])).size,
    最差年度: rows.slice().sort((a, b) => a['現行策略'] - b['現行策略'])[0]['項目'] };
}
fs.writeFileSync(__dirname + '/c1_render_check.json', JSON.stringify(out, null, 1)); const v = out.v2; delete v.表; console.log(JSON.stringify(out.v2), JSON.stringify(out['現行'].標灰年度), out['現行'].風險提示_2008策略);
