#!/usr/bin/env python3
"""MON-50 口徑獨立確認（監控員自寫；不 import DATA-06／NEW-06 任何程式）。一律 python3 -I -B，以路徑參數讀取。
用法：python3 -I -B mon50_definition.py <research/tw_stock_selection> > definition_stdout.txt
(a) 本機已下載的官方說明：data.gov.tw 6024 說明（datagov_finance_datasets.json）、央行金融統計月報頁（cbc/probe/cp-532-104915.html）連結標題。
(b) 結構檢查：年資料 Y01 與月資料 M01 的關係（日平均年資料≈12 個月平均；月底年資料＝12 月值）。
(c) 新聞稿初值（cbc_m1b_m2_vintage.csv，日平均）分別對 EF15M01、EF17M01 的 M1B、M2 年增率逐月比對。
"""
import sys, os, re, gzip, csv, json, io
import numpy as np, pandas as pd

RS = sys.argv[1]
CBC = os.path.join(RS, 'raw/ext_macro/cbc/6024_貨幣總計數')
VIN = os.path.join(RS, 'raw/ext_macro_vintage')

print('== (a) 本機官方說明')
d = json.load(open(os.path.join(RS, 'agents/data01_source_map/datagov_finance_datasets.json'), encoding='utf-8'))
def walk(x):
    if isinstance(x, dict):
        if str(x.get('id')) == '6024':
            yield x
        for v in x.values():
            yield from walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk(v)
for x in walk(d):
    urls = x['url'].split(';'); desc = re.split('、', x['desc'])
    print('data.gov.tw 6024：url 數', len(urls), '說明項數', len(desc))
    for u, s in zip(urls, desc):
        print('  ', os.path.basename(u), '<->', s)
t = open(os.path.join(VIN, 'cbc/probe/cp-532-104915.html'), encoding='utf-8', errors='replace').read()
print('央行金融統計月報頁 cp-532-104915.html：')
for m in re.finditer(r'<a [^>]*href="([^"]*EF1[57][^"]*)"[^>]*title="([^"]*)"', t):
    print('  ', os.path.basename(m.group(1)), 'title=', m.group(2))
i = t.find('5. 貨幣總計數')
print('  文字：', re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', t[i:i + 2500]))[:120])


def rd(fn):
    a = pd.read_csv(io.StringIO(gzip.open(os.path.join(CBC, fn)).read().decode('utf-8-sig')), dtype=str)
    a.columns = [re.sub(r'\s', '', c) for c in a.columns]
    a = a.set_index(a.columns[0])
    return a.apply(lambda s: pd.to_numeric(s.replace('-', np.nan), errors='coerce'))

M = {k: rd(k + '.csv.gz') for k in ('EF15M01', 'EF17M01', 'EF15Y01', 'EF17Y01')}
lv = {'M1B': '貨幣總計數-Ｍ１Ｂ-原始值', 'M2': '貨幣總計數-Ｍ２-原始值', '通貨': '貨幣機構以外各部門持有通貨-原始值'}
yy = {'M1B': '貨幣總計數-Ｍ１Ｂ-年增率', 'M2': '貨幣總計數-Ｍ２-年增率'}

print('\n== (b) 年資料 vs 月資料（2000～2025 每年；相對誤差 |Y−x|/Y 的最大值）')
for fam in ('EF15', 'EF17'):
    m = M[fam + 'M01']; y = M[fam + 'Y01']
    for k, c in lv.items():
        e_mean, e_dec = [], []
        for yr in range(2000, 2026):
            ms = m.loc[[f'{yr}M{mm:02d}' for mm in range(1, 13)], c]
            Y = y.at[str(yr), c]
            e_mean.append(abs(Y - ms.mean()) / Y); e_dec.append(abs(Y - ms.iloc[-1]) / Y)
        print(f'  {fam} {k:3s}: 年值 vs 12 月平均 max {max(e_mean):.5f}；年值 vs 12 月值 max {max(e_dec):.5f}')

print('\n== (b2) 農曆春節月通貨（M01 當月 / 前月 −1）：月底數在除夕前後應大幅跳動；日平均較平滑')
for ym in ('2024M01', '2024M02', '2025M01', '2025M02', '2026M01', '2026M02'):
    p = pd.Period(ym.replace('M', '-'), 'M') - 1; pm = f'{p.year}M{p.month:02d}'
    print('  ', ym, ' '.join(f"{fam} {M[fam+'M01'].at[ym, lv['通貨']] / M[fam+'M01'].at[pm, lv['通貨']] - 1:+.4f}" for fam in ('EF15', 'EF17')))

print('\n== (c) 新聞稿初值（日平均）對 EF15M01／EF17M01')
v = pd.read_csv(os.path.join(VIN, 'cbc_m1b_m2_vintage.csv'), dtype=str)
rows = []
for _, r in v.iterrows():
    ym = r['data_month'].replace('-', 'M')
    rec = dict(data_month=r['data_month'], m1b_init=float(r['m1b_yoy']), m2_init=float(r['m2_yoy']))
    for fam in ('EF15', 'EF17'):
        rec[f'm1b_{fam}'] = M[fam + 'M01'].at[ym, yy['M1B']]; rec[f'm2_{fam}'] = M[fam + 'M01'].at[ym, yy['M2']]
    rows.append(rec)
c = pd.DataFrame(rows)
for fam in ('EF15', 'EF17'):
    for k in ('m1b', 'm2'):
        dd = (c[f'{k}_init'] - c[f'{k}_{fam}']).abs()
        c[f'd_{k}_{fam}'] = c[f'{k}_init'] - c[f'{k}_{fam}']
        print(f'  {fam} {k:3s}: n={dd.notna().sum()} |差| 中位 {dd.median():.4f} 最大 {dd.max():.4f}  ≤0.005 {int((dd <= 0.005 + 1e-9).sum())}  ≤0.01 {int((dd < 0.01).sum())}  >0.1 {int((dd > 0.1).sum())}')
    for per in (('2007-07', '2011-12'), ('2012-01', '2026-10')):
        s = c[(c.data_month >= per[0]) & (c.data_month <= per[1])]
        mx = max(s[f'd_m1b_{fam}'].abs().max(), s[f'd_m2_{fam}'].abs().max())
        nb = int(((s[f'd_m1b_{fam}'].abs() < 0.0051) & (s[f'd_m2_{fam}'].abs() < 0.0051)).sum())
        print(f'     {per[0]}～{per[1]} n={len(s)}：兩者 |差|≤0.005（2 位小數捨入範圍）{nb} 月；|差|最大 {mx:.4f}')
s = c[c.data_month >= '2012-01']
bad = s[(s['d_m1b_EF15'].abs() > 0.0051) | (s['d_m2_EF15'].abs() > 0.0051)]
print('  2012 起 EF15 超出捨入範圍的月：', bad[['data_month', 'm1b_init', 'm1b_EF15', 'm2_init', 'm2_EF15']].round(5).to_dict('records'))
print('  2026-10：', c[c.data_month == '2026-10'][['m1b_init', 'm2_init', 'm1b_EF15', 'm2_EF15', 'm1b_EF17', 'm2_EF17']].round(5).to_dict('records'))
big = c.loc[c['d_m2_EF15'].abs() > 0.2, ['data_month', 'm2_init', 'm2_EF15', 'm2_EF17']]
print('  EF15 M2 |差|>0.2 的月：', big.round(4).to_dict('records'))
c.round(6).to_csv(sys.argv[2] if len(sys.argv) > 2 else os.devnull, index=False)
