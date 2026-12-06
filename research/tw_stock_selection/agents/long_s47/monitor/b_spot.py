#!/usr/bin/env python3
"""MON-32 B2／B4：
B2 抽 14 筆「S100_D8 主路徑買進」日期×代號（2008～2026 分散）：面板開盤 P.O、原始收盤 P.C、成交金額 P.AMT 與原始日 K 逐筆比對；
   0050：面板 P.E50（含息銜接）對 v2 e50_spliced.csv 6 個日期；P.E50O_raw 對原始日 K 0050 開盤 4 個日期（2015-01-05 起）。
B4 事件：0050 2025-06-18 一拆四（原始價 188.65→47.5）在含息序列上的日報酬；0050 含息序列 2008～2026 最大單日漲跌；
   navs_family 336 欄每日報酬最大值（配置題不應出現超過個股漲跌幅限制的單日跳動）。
python3 -I -B b_spot.py → b_spot.json"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
P, U = T.panel(); T._set_version('v3')
r = T.run(sat_w=1.0, div=8)                       # 只為取得買進清單（抽樣對象），淨值已在 indep_rerun 獨立驗證
lg = r.trades_j
rng = np.random.default_rng(4732)
lg = lg.assign(year=P.IDX[lg['ent_t'].to_numpy()].year)
picks = []
for y in rng.choice(sorted(lg['year'].unique()), 14, replace=False):
    x = lg[lg.year == y]; i = int(rng.integers(len(x))); picks.append((int(x['ent_t'].iloc[i]), int(x['j'].iloc[i])))
pre = None; out = dict(B2_stock=[], B2_e50=[], B2_e50open=[], B4={})
for t, j in sorted(picks):
    d = P.IDX[t]; code = str(P.COLS[j])
    if d < pd.Timestamp('2015-07-01'):
        if pre is None:
            pre = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
        rr = pre[(pre.date == d) & (pre.code == code)]; src = 'asoul_twse_2007_2015H1'
    else:
        f = RAW / 'tsd_extra' / 'daily' / str(d.year) / f'{d:%Y-%m}.parquet'
        x = pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'amount']); x['date'] = pd.to_datetime(x['date'])
        rr = x[(x.date == d) & (x.code == code)]; src = f.name
    ro, rc, ra = [float(rr[c].iloc[0]) if len(rr) else None for c in ('open', 'close', 'amount')]
    out['B2_stock'].append(dict(date=str(d.date()), code=code, src=src, O_panel=float(P.O[t, j]), O_raw=ro, C_panel=float(P.C[t, j]), C_raw=rc,
                                AMT_panel=float(P.AMT[t, j]), AMT_raw=ra,
                                match=bool(ro is not None and abs(ro - P.O[t, j]) < 1e-9 and abs(rc - P.C[t, j]) < 1e-9 and abs(ra - P.AMT[t, j]) < 0.5)))
sp = pd.read_csv(AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
for ds in ('2008-03-14', '2011-08-09', '2015-08-24', '2020-03-19', '2023-07-18', '2026-10-22'):
    t = int(np.searchsorted(P.IDX.values, np.datetime64(ds)))
    out['B2_e50'].append(dict(date=str(P.IDX[t].date()), E50_panel=float(P.E50[t]), spliced=float(sp.loc[P.IDX[t]]), match=bool(abs(P.E50[t] - sp.loc[P.IDX[t]]) < 1e-6)))
for ds in ('2016-05-03', '2019-11-21', '2025-06-19', '2026-09-15'):
    t = int(np.searchsorted(P.IDX.values, np.datetime64(ds))); d = P.IDX[t]
    x = pd.read_parquet(RAW / 'tsd_extra' / 'daily' / str(d.year) / f'{d:%Y-%m}.parquet', columns=['date', 'code', 'open']); x['date'] = pd.to_datetime(x['date'])
    ro = float(x[(x.date == d) & (x.code == '0050')]['open'].iloc[0])
    out['B2_e50open'].append(dict(date=str(d.date()), E50O_raw_panel=float(P.E50O_raw[t]), raw_open=ro, match=bool(abs(P.E50O_raw[t] - ro) < 1e-9)))
e = pd.Series(P.E50, index=P.IDX).loc['2008-01-02':]; er = e.pct_change()
out['B4']['e50_split_2025'] = {str(k.date()): float(v) for k, v in er.loc['2025-06-09':'2025-06-20'].items()}
out['B4']['e50_max_abs_daily'] = dict(value=float(er.abs().max()), date=str(er.abs().idxmax().date()))
nf = pd.read_csv(HERE.parent / 'navs_family.csv.gz', index_col=0, parse_dates=True)
rt = nf.pct_change().iloc[1:]
mx = rt.abs().max(); out['B4']['navs_family_max_abs_daily'] = dict(value=float(mx.max()), col=str(mx.idxmax()), date=str(rt[mx.idxmax()].abs().idxmax().date()))
out['B4']['n_cols_daily_gt_10pct'] = int((mx > 0.10).sum())
(HERE / 'b_spot.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(sum(o['match'] for o in out['B2_stock']), '/', len(out['B2_stock']), '| e50', sum(o['match'] for o in out['B2_e50']), '/6 | e50open', sum(o['match'] for o in out['B2_e50open']), '/4')
for o in out['B2_stock']: print(o['date'], o['code'], o['O_panel'], o['O_raw'], o['C_panel'], o['C_raw'], round(o['AMT_panel']), o['AMT_raw'], o['match'])
print(json.dumps(out['B2_e50'] + out['B2_e50open'], ensure_ascii=False)); print(json.dumps(out['B4'], ensure_ascii=False))
