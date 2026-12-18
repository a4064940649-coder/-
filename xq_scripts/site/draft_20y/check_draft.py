#!/usr/bin/env python3
"""【草稿自我檢查】把草稿裡的每個數字回頭對來源檔。和 make_longrun.py 分開寫、不共用程式碼。
用法：python3 -I -B xq_scripts/site/draft_20y/check_draft.py   → 印出核對表（Markdown），並寫 check_table.md
只讀檔，不改任何既有檔；不連網；不跑回測；不跑每日稽核（那支會寫 log.csv）。
檢查三類：
  A. longrun.json 每一列的每個數字欄 → 在該列「出處」列出的來源行裡找得到同一個數字。
  B. 逐年 21 列 → 重新讀 rep_s154/out_extend.json 的原值比對（差 < 0.005），並對 S154 FINDINGS 第 185 行。
  C. 頁面草稿 index_draft.html 裡寫死的數字（不是資料綁定的）→ 逐一對來源行。
另外：D. 每日稽核 daily_check.py 讀哪些網站檔、草稿有沒有動到。
"""
import json, re, sys, hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TW = ROOT / 'research' / 'tw_stock_selection'
out = []
P = lambda s='': out.append(s)
cache = {}


def lines(rel):
    if rel not in cache:
        cache[rel] = (ROOT / rel).read_text(encoding='utf-8').split('\n')
    return cache[rel]


def forms(v):
    """一個數字在來源文字裡可能的寫法。"""
    a = abs(v); sgn = '−' if v < 0 else ''
    c = {sgn + ('%.2f' % a), sgn + ('%.1f' % a) if round(a, 1) == a else None, sgn + ('%d' % a) if a == int(a) else None,
         sgn + ('%.4f' % a)}
    return [x for x in c if x]


LR = json.loads((HERE / 'longrun.json').read_text(encoding='utf-8'))
rows = LR['rows']
NUMF = ['現行策略', '凍結規則版', '0050', '策略最大回撤', '0050最大回撤', '範圍低', '範圍高']
n_ok = n_bad = 0
bad = []

# ---------------------------------------------------------------- A
P('### A. longrun.json 各列數字 ↔ 來源行（逐年列見 B）')
P()
P('| 區塊 | 項目 | 欄位 | 草稿值 | 找到的來源（檔:行） | 來源原文片段 | 結果 |')
P('|---|---|---|---|---|---|---|')
for r in rows:
    if r['區塊'] in ('逐年', '資料不足'):
        continue
    cites = re.findall(r'(research/[^\s；:（]+):L(\d+)', r['出處'])
    fields = [(f, r[f]) for f in NUMF if r[f] is not None] + ([('贏0050', r['贏0050'])] if r['贏0050'] else [])
    for f, v in fields:
        hit = None
        for rel, ln in cites:
            s = lines(rel)[int(ln) - 1]
            if rel.endswith('.json'):                 # JSON 來源：往下 40 行內找原值
                blk = '\n'.join(lines(rel)[int(ln) - 1:int(ln) + 40])
                for m in re.finditer(r'-?\d+\.\d+', blk):
                    if isinstance(v, (int, float)) and abs(float(m.group()) * 100 - v) < 0.005:
                        hit = (rel, ln, m.group()); break
                if not isinstance(v, (int, float)):           # 「贏／年數」：JSON 裡的 years_win、years
                    w = re.search(r'"years_win": (\d+)', blk); n = re.search(r'"years": (\d+)', blk)
                    if w and n and '%s／%s' % (w.group(1), n.group(1)) == v: hit = (rel, ln, 'years_win %s、years %s' % (w.group(1), n.group(1)))
            else:
                cands = forms(v) if isinstance(v, (int, float)) else [v, v.replace('／', ' 勝 ').split(' 勝 ')[0] + ' 勝', v.replace('／21', ' 年贏 0050')]
                for c in cands:
                    i = s.find(c)
                    if i >= 0 and (not isinstance(v, (int, float)) or not (i > 0 and (s[i - 1].isdigit() or s[i - 1] == '.'))):
                        hit = (rel, ln, s[max(0, i - 14):i + len(c) + 10].replace('|', '¦').strip()); break
            if hit: break
        ok = hit is not None
        n_ok += ok; n_bad += (not ok)
        if not ok: bad.append((r['項目'], f, v))
        vs = ('%.2f' % v).replace('-', '−') if isinstance(v, float) else str(v)
        P('| %s | %s | %s | %s | %s | %s | %s |' % (r['區塊'], r['項目'], f, vs, ('%s:L%s' % (hit[0].split('agents/')[-1].split('governance/')[-1], hit[1])) if ok else '—', hit[2] if ok else '—', '相符' if ok else '**不符**'))
P()

# ---------------------------------------------------------------- B
P('### B. 逐年 21 列 ↔ rep_s154/out_extend.json 原值、S154 FINDINGS 第 185 行')
P()
J = json.loads((TW / 'agents/rep_s154/out_extend.json').read_text(encoding='utf-8'))
ya = {y['year']: y for y in J['results']['V_BRIDGE']['win20']['yearly']}
ym = {y['year']: y for y in J['results']['V_MASK']['win20']['yearly']}
s185 = lines('research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md')[184]
P('| 年 | 草稿：策略／凍結規則版／0050 | 來源原值 ×100（V_BRIDGE／V_MASK／0050） | 最大差 | S154 第 185 行有同一組（策略／0050） | 贏 0050（草稿／來源） | 結果 |')
P('|---|---|---|---|---|---|---|')
wins = 0
for r in rows:
    if r['區塊'] != '逐年': continue
    y = int(r['項目']); a, m = ya[y], ym[y]
    d = max(abs(r['現行策略'] - a['strat'] * 100), abs(r['凍結規則版'] - m['strat'] * 100), abs(r['0050'] - a['e0050'] * 100))
    tok = '11.29／8.91' if y == 2006 else '%d %s／%s' % (y, ('%.2f' % r['現行策略']).replace('-', '−'), ('%.2f' % r['0050']).replace('-', '−'))
    in185 = tok in s185
    wsrc = '是' if a['win'] else '否'; wins += r['贏0050'] == '是'
    ok = d < 0.005 + 1e-9 and in185 and wsrc == r['贏0050'] and (a['strat'] > a['e0050']) == a['win']
    n_ok += ok; n_bad += (not ok)
    if not ok: bad.append(('逐年', y))
    P('| %d | %.2f／%.2f／%.2f | %.4f／%.4f／%.4f | %.4f | %s | %s／%s | %s |' % (y, r['現行策略'], r['凍結規則版'], r['0050'], a['strat'] * 100, m['strat'] * 100, a['e0050'] * 100, d, '是' if in185 else '否', r['贏0050'], wsrc, '相符' if ok else '**不符**'))
P()
P('逐年列數 %d；其中贏 0050 %d 年（來源 years_win＝%d；這是「帳戶 2006-01 開張版」，嚴格版 16 年的逐年明細資料不足）。' % (sum(r['區塊'] == '逐年' for r in rows), wins, J['results']['V_BRIDGE']['win20']['years_win']))
P()

# ---------------------------------------------------------------- C
P('### C. 頁面草稿寫死的數字 ↔ 來源行')
P()
html = (HERE / 'index_draft.html').read_text(encoding='utf-8')
REP, REPB, DEC, S154 = ('research/tw_stock_selection/agents/rep_s154/REPLICATION.txt', 'research/tw_stock_selection/agents/rep_s154b/REPLICATION.txt',
                        'research/tw_stock_selection/governance/DECISIONS.md', 'research/tw_stock_selection/agents/s154_long_horizon/FINDINGS.md')
dl = lambda no: next(i for i, s in enumerate(lines(DEC), 1) if '| %s |' % no in s)
STATIC = [  # (頁面上的字, 來源檔, 行, 來源行裡要找到的字)
    ('100 萬 → 約 7,183 萬', REP, 89, '期末 7,183 萬'),
    ('100 萬 → 約 1,509 萬', REP, 34, '1,509 萬'),
    ('帳戶在 2006-10-20 才開張', REP, 89, '帳戶改在 2006-10-20 當天才開張'),
    ('帳戶 2006 年 1 月就開張', REP, 26, '帳戶 2006-01-02 起跑'),
    ('21 個年度裡', DEC, dl('D-152'), '21 個曆年中 16 年贏 0050'),
    ('20 種情況', REP, 40, '20 條路徑'),
    ('2013 年營收改成合併報表那一年怎麼銜接', REPB, 35, '2013 年改採合併營收那一年怎麼算年增量'),
    ('贏的幅度幾乎都來自 2019 年以後', DEC, dl('D-151'), '超額幾乎全在 2019 年後'),
    ('−55% ～ −65%', DEC, dl('D-157'), '壞情況 −55%～−65%'),
    ('20 次裡最差的那 1 次', REPB, 74, '20 條裡最差的那 1 條'),
    ('一到三成', DEC, dl('D-157'), '至少腰斬一次約一到三成'),
    ('3% ～ 9%', DEC, dl('D-157'), '未來 5 年約 3%～9%'),
    ('6% ～ 19%', DEC, dl('D-157'), '10 年約 6%～19%'),
    ('沒有比較抗跌', DEC, dl('D-157'), '並未較抗跌'),
    ('−60% ～ −70%', REPB, 52, '−60%～−70%'),
    ('沒見過的情況可能更糟', REPB, 169, '真正沒見過的情況可能更糟'),
    ('對門檻很敏感', DEC, dl('D-157'), '機率對門檻極敏感'),
    ('沒有發現偷看未來資料的問題', DEC, dl('D-152'), '未發現前視'),
    ('股價只有一個來源', DEC, dl('D-152'), '日 K 單一來源'),
    ('含息報酬用的是非官方資料', DEC, dl('D-152'), '0050 含息非官方'),
    ('有 9 檔後來下市的股票沒有股價', DEC, dl('D-152'), '9 檔下市股無價格'),
    ('約兩成下市公司缺營收資料', DEC, dl('D-152'), '約兩成下市公司缺營收'),
    ('除權息當天的漲跌記為 0', REP, 65, '2014 年以前除權息日報酬記 0'),
    ('整段 70 筆', REP, 52, '「70 筆」是 2006-01～2007-12 整段的數字'),
    ('新買進的 43 筆', REP, 52, '新進場只有 43 筆'),
    ('大部分的錢其實放在 0050', REP, 85, '延伸段有 64% 的錢放在 0050'),
    ('賺的錢集中在少數幾筆', DEC, dl('D-152'), '前 5 筆占延伸段選股損益 66%'),
    ('多約 0.5 個百分點', REP, 88, '（+0.5 個百分點）'),
    ('只有一方算過', REP, 89, '帳戶狀態敏感度'),
    ('2006 年從 10 月 20 日起算', REP, 37, '2006 窗內 11.29／8.91'),
    ('2026 年到 10 月 22 日', REP, 26, '2006-10-20～2026-10-22'),
    ('17 年贏 0050', REP, 35, '17／21'),
    ('2008 年金融海嘯前後', REP, 30, '2007-10-29→2008-10-27→2009-12-14'),
    ('20 年裡最差的是 2008 年', S154, 185, '2008 −38.51／−43.32'),
]
P('| 頁面上的字 | 頁面有這段字 | 來源（檔:行） | 來源行裡的字 | 結果 |')
P('|---|---|---|---|---|')
for page, rel, ln, tok in STATIC:
    inpage = page in html; insrc = tok in lines(rel)[ln - 1]
    ok = inpage and insrc; n_ok += ok; n_bad += (not ok)
    if not ok: bad.append(('頁面', page))
    P('| %s | %s | %s:L%d | %s | %s |' % (page, '是' if inpage else '否', rel.split('agents/')[-1].split('governance/')[-1], ln, tok, '相符' if ok else '**不符**'))
P()
# 新區塊裡所有出現的數字，確認沒有漏核對的
sec = html[html.index('<section class="card" id="longrun">'):html.index('<section class="card" id="risk">')]
text = re.sub(r'<[^>]+>', ' ', sec)
nums = sorted(set(re.findall(r'[−-]?\d[\d,]*(?:\.\d+)?%?', text)), key=lambda s: (len(s), s))
P('新區塊裡寫死的數字字串（去掉標籤後）共 %d 種：%s' % (len(nums), '、'.join(nums)))
P()
bound = re.findall(r'data-draw="(lr|rk)"[^>]*data-field="([^"]+)" data-where="項目=([^"]+)"', html[html.index('id="longrun"'):html.index('id="rules"')])
miss = []
items = {r['項目']: r for r in rows}
RISK = {r['項目']: r for r in json.loads((HERE.parent / 'data' / 'risk.json').read_text(encoding='utf-8'))['rows']}
for kind, f, it in bound:
    src = items if kind == 'lr' else RISK
    if it not in src or src[it].get(f) is None: miss.append((kind, it, f))
P('資料綁定（data-draw＝lr／rk）共 %d 個，對不到資料列或欄位是空值的：%d 個%s。' % (len(bound), len(miss), '' if not miss else ' ' + str(miss)))
n_bad += len(miss)
P()

# ---------------------------------------------------------------- D
P('### D. 每日稽核 daily_check.py 讀的網站檔，草稿有沒有動到')
P()
dc = (TW / 'agents/audit_daily/daily_check.py').read_text(encoding='utf-8')
uses = sorted(set(re.findall(r"SITE / '([^']+)'(?: / '([^']+)')?", dc)))
P('- 程式裡 `SITE / …` 的引用：%s；另外用 `SITE.glob(\'navs_*.csv.gz\')` 複製淨值檔。' % '、'.join('/'.join(x for x in u if x) for u in uses))
P('- 程式裡有沒有讀 risk.json／yearly.json／index.html／longrun：%s。' % ('有' if re.search(r'risk|yearly|index\.html|longrun', dc) else '沒有'))
P('- 48.86／34.46／46.42 的來源：重跑 official_nav/run_official.py 得到的 res（strats["E0|W10_70"] 的 cagr_since2019、cagr_full、paths_summary.cagr19_median）；381 是在 res 文字裡找 `\\b381\\b`。都不是從網站頁面或 risk.json 讀的。')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()[:16]
P('- 草稿沒有動到的檔（sha256 前 16 碼，供稽核比對）：' + '；'.join('%s %s' % (n, sha(HERE.parent / n)) for n in ['index.html', 'build_site_data.py', 'make_guide.py', 'data/risk.json', 'data/yearly.json', 'data/rules.json', 'data/status.json', 'data/live.json', 'navs_official.csv.gz']))
P()
P('**合計：相符 %d 項、不符 %d 項。**%s' % (n_ok, n_bad, '' if not bad else ' 不符清單：' + str(bad)))
(HERE / 'check_table.md').write_text('\n'.join(out) + '\n', encoding='utf-8')
print('\n'.join(out[-14:]))
sys.exit(1 if n_bad else 0)
