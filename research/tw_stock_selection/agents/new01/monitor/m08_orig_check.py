#!/usr/bin/env python3
"""MON-37 B2：抽 12 個（日期×代號）對官方原檔 daily_orig（cp950 原樣）逐欄比對乾淨表 cb_daily（含引擎用到的交易 4 筆進出場日、89335 末日）。python3 -I -B m08_orig_check.py"""
import gzip, csv, io, pandas as pd
RS = '/home/user/-/research/tw_stock_selection/raw/ext_cb'
picks = [('2007-12-31', '55121'), ('2008-01-02', '12101'), ('2008-10-20', '53462'), ('2008-10-17', '59053'), ('2014-06-13', '30162'), ('2014-03-19', '30162'),
         ('2020-06-29', '89335'), ('2022-09-14', '89335'), ('2023-06-08', '89335'), ('2023-04-17', '49163'), ('2026-05-12', '60151'), ('2026-10-22', '81042')]
cache = {}
bad = 0
for dt, cid in picks:
    y = dt[:4]; f = f'{RS}/daily_orig/{y}/RSta0113.{dt.replace("-", "")}-C.csv.gz'
    txt = gzip.open(f).read().decode('cp950', errors='replace')
    row = None; cur = None
    for r in csv.reader(io.StringIO(txt)):
        if r and r[0] == 'BODY':
            if r[1].strip(): cur = r[1].strip()
            if cur == cid and r[3].strip() == '等價': row = r; break
    if y not in cache: cache[y] = pd.read_csv(f'{RS}/cb_daily/cb_daily_{y}.csv.gz', dtype={'cb_id': str})
    c = cache[y]; c = c[(c.date == dt) & (c.cb_id == cid) & (c.trade_type == '等價')].iloc[0]
    def num(s):
        s = s.strip().replace(',', ''); return float(s) if s not in ('', '--', '---') else float('nan')
    o = dict(close=num(row[4]), open=num(row[6]), units=num(row[10]), next_ref=num(row[13]), next_limit_up=num(row[14]))
    cl = {k: float(c[k]) for k in o}
    ok = all((pd.isna(o[k]) and pd.isna(cl[k])) or abs(o[k] - cl[k]) < 1e-9 for k in o)
    bad += (not ok)
    print(dt, cid, '原檔', o, '｜乾淨表', cl, '相符' if ok else '不符')
print('不符筆數', bad, '／', len(picks))
