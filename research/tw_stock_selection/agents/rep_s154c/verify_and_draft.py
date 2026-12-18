#!/usr/bin/env python3
"""只讀本目錄存下的淨值檔，不 import replib，自寫公式重算主數字與逐年；另產生網站草稿列。python3 -I -B verify_and_draft.py"""
import json
from pathlib import Path
import pandas as pd
HERE = Path(__file__).resolve().parent
d = pd.read_csv(HERE / 'nav_strict_2006_10_20.csv.gz', parse_dates=['date']).set_index('date')
s, b = d['strict_nav'], d['e50_tr_index']
days = (s.index[-1] - s.index[0]).days
cagr = (s.iloc[-1] / s.iloc[0]) ** (365.25 / days) - 1
cagr50 = (b.iloc[-1] / b.iloc[0]) ** (365.25 / days) - 1
def mdd(x):
    dd = x / x.cummax() - 1; t = dd.idxmin(); p = x[:t].idxmax(); r = x[t:][x[t:] >= x[p]]
    return dd.min(), str(p.date()), str(t.date()), (str(r.index[0].date()) if len(r) else None)
print('rows', len(s), s.index[0].date(), s.index[-1].date(), 'start', s.iloc[0])
print('cagr', repr(float(cagr)), 'mdd', mdd(s), 'final', repr(float(s.iloc[-1])))
print('0050 cagr', repr(float(cagr50)), 'mdd', mdd(b), 'final per 1m', float(b.iloc[-1] / b.iloc[0] * 1e6))
ye = s.groupby(s.index.year).last(); be = b.groupby(b.index.year).last()
ys = ye / ye.shift(1).fillna(s.iloc[0]) - 1; yb = be / be.shift(1).fillna(b.iloc[0]) - 1
win = ys > yb
print('years', len(ys), 'win', int(win.sum()), 'lost', [int(y) for y in ys.index[~win]])
y0 = pd.read_csv(HERE / 'yearly_strict.csv').set_index('year')
print('max abs diff vs yearly_strict.csv', float((ys - y0['strict']).abs().max()), float((yb - y0['e0050']).abs().max()))
print('2006 段平均持股比重', float(d.loc[:'2006-12-29', 'stock_w'].mean()), '首個有持股日', d.index[d['npos'] > 0][0].date())
src = 'research/tw_stock_selection/agents/rep_s154c/'
rows = []
for y in ys.index:
    per = '2006-10-20 起' if y == 2006 else ('到 2026-10-22' if y == 2026 else '全年')
    note = '整體 20 年嚴格版（帳戶 2006-10-20 當天才開張；23.82%、16 年贏的那一版）。凍結規則版（V_MASK）在這個算法下的逐年：資料不足（沒有算過）。'
    if y == 2006:
        note += '這一年只有 2006-10-20～2006-12-29 共 49 個交易日；帳戶開張後到 2006-11-14 才第一次進場，之前全放 0050。小輸 0050 0.36 個百分點，是與 2006-01 開張版（17 年贏）唯一勝負不同的年度。'
    rows.append({'區塊': '逐年', '項目': str(int(y)), '期間': per, '現行策略': round(float(ys[y]) * 100, 2), '凍結規則版': None, '0050': round(float(yb[y]) * 100, 2), '單位': '%',
                 '策略最大回撤': None, '0050最大回撤': None, '贏0050': '是' if win[y] else '否', '範圍低': None, '範圍高': None, '說明': note,
                 '複核': '只有 REP-S154 一方算過（自寫引擎；REP-S154C 補件重跑，主數字與原紀錄逐位相符）。0050 欄與 2006-01 開張版逐年表相同。待數據稽核部由淨值檔重算。',
                 '出處': src + 'yearly_strict.csv；' + src + 'nav_strict_2006_10_20.csv.gz；' + src + 'out_strict.json（strict.yearly）；research/tw_stock_selection/agents/rep_s154/audit_3_coverage_exdiv.log 最後一行'})
out = {'狀態': '草稿（REP-S154C 補件；未經數據稽核部核對；未寫入 longrun.json）', '產生日': '2026-12-18', '版本': '整體20年_嚴格版（帳戶 2006-10-20 開張，V_BRIDGE）',
       '彙總': {'年化%': round(float(cagr) * 100, 2), '最大回撤%': round(float(mdd(s)[0]) * 100, 2), '贏0050': f'{int(win.sum())}／{len(ys)}', '輸的年度': [int(y) for y in ys.index[~win]],
                '期末值': round(float(s.iloc[-1]), 2), '0050年化%': round(float(cagr50) * 100, 2), '0050最大回撤%': round(float(mdd(b)[0]) * 100, 2)}, 'rows': rows}
(HERE / 'longrun_yearly_strict_draft.json').write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n')
print(json.dumps(out['彙總'], ensure_ascii=False)); print(json.dumps(rows[0], ensure_ascii=False))
