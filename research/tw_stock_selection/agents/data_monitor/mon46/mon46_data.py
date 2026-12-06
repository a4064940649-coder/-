#!/usr/bin/env python3
"""MON-46 資料檢查（不 import 任何研究員程式）：
(1) 交易日曆：panel_cs 日期 vs 市場層級主日曆（2015 前 asoul、2015 起 tsd_extra/daily twse），2008-01～2026-10-22。
(2) G01（data_panel 缺 2024-01-02～02-05）：panel_cs 與 0050（e50_spliced）在該段是否有逐日資料；2024-02-15 有無 25 日累積跳點；
    panel_cs 收盤／開盤／成交值與 tsd 日 K 逐格比對（2024-01-02～02-15）。
(3) B2 抽樣：凍結格持股的 12 個日期×代號，panel_cs 開盤／收盤／成交值 vs tsd 日 K（2015 起）或 asoul（2015 前）；月營收 tw_revenue vs revenue_raw。
(4) G02（2018-01-13 假列）、0050 分割停牌 2025-06-11～17 在 panel_cs／e50 的處理。
python3 -I -B mon46_data.py > data_stdout.txt"""
import glob
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'; AG = RS / 'agents'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
OUT = Path(__file__).resolve().parent
END = pd.Timestamp('2026-10-22')

z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
IDX = pd.DatetimeIndex(z['IDX']); COLS = np.array(z['COLS']).astype(str)
ci = {c: j for j, c in enumerate(COLS)}; di = {d: i for i, d in enumerate(IDX)}
O, C, AMT, CHG, MK = z['O'], z['C'], z['AMT'], z['CHG'], z['MK']
print('panel_cs', IDX.min().date(), IDX.max().date(), len(IDX), '日 ×', len(COLS), '檔')

# ---------------- (1) 日曆
dl = []
for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))):
    x = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'amount', 'change'])
    dl.append(x[x['market'] == 'twse'])
tw = pd.concat(dl, ignore_index=True); tw['date'] = pd.to_datetime(tw['date']); tw['code'] = tw['code'].astype(str)
cal_tsd = set(tw['date'].unique())
aso = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close', 'amount', 'change'])
aso['date'] = pd.to_datetime(aso['date'])
cal_aso = set(aso['date'].unique())
T1 = pd.Timestamp('2015-01-01')
master = pd.DatetimeIndex(sorted({d for d in cal_aso if d < T1} | {d for d in cal_tsd if d >= T1}))
mw = master[(master >= '2007-12-31') & (master <= END)]
pw = IDX[(IDX >= '2007-12-31') & (IDX <= END)]
print('\n(1) 日曆 2007-12-31～2026-10-22：主日曆', len(mw), '日；panel_cs', len(pw), '日；主日曆有 panel 沒有',
      len(mw.difference(pw)), list(mw.difference(pw).date)[:10], '；panel 有主日曆沒有', len(pw.difference(mw)), list(pw.difference(mw).date)[:10])
print('    panel 含 2018-01-13（G02 假列）？', pd.Timestamp('2018-01-13') in di, '；含 2025-06-11～17？',
      all(pd.Timestamp(d) in di for d in ['2025-06-11', '2025-06-12', '2025-06-13', '2025-06-16', '2025-06-17']))

# ---------------- (2) G01
g01 = IDX[(IDX >= '2024-01-02') & (IDX <= '2024-02-05')]
mg = master[(master >= '2024-01-02') & (master <= '2024-02-05')]
print('\n(2) G01 段 2024-01-02～02-05：主日曆', len(mg), '日；panel_cs', len(g01), '日；每日上市有成交檔數（MK=1 且 C>0）最少',
      int(((MK[[di[d] for d in g01]] == 1) & (C[[di[d] for d in g01]] > 0)).sum(1).min()))
# 2024-02-15 的報酬分布
t15 = di[pd.Timestamp('2024-02-15')]
has = np.isfinite(C) & (C > 0)
with np.errstate(invalid='ignore', divide='ignore'):
    r_raw = CHG / (C - CHG)
for d in ['2024-01-02', '2024-01-31', '2024-02-05', '2024-02-15', '2024-02-16']:
    t = di[pd.Timestamp(d)]; m = has[t] & (MK[t] == 1) & np.isfinite(r_raw[t])
    a = np.abs(r_raw[t][m])
    print(f'    {d} 上市有成交 {m.sum()} 檔：|漲跌÷參考價| 最大 {a.max():.4f}、>10.5% 檔數 {(a > 0.105).sum()}')
# panel vs tsd 逐格（G01 段＋02-15）
seg = tw[(tw['date'] >= '2024-01-02') & (tw['date'] <= '2024-02-15') & tw['code'].isin(ci)].copy()
seg = seg[seg['date'].isin(di)]
ti = seg['date'].map(di).to_numpy(); tj = seg['code'].map(ci).to_numpy()
for nm, A, col in (('收盤', C, 'close'), ('開盤', O, 'open'), ('成交值', AMT, 'amount'), ('漲跌價差', CHG, 'change')):
    a = A[ti, tj].astype(float); b = pd.to_numeric(seg[col], errors='coerce').to_numpy(float)
    ok = np.isfinite(a) & np.isfinite(b)
    print(f'    panel_cs vs tsd 日K {nm}：共同 {ok.sum()} 格，最大差 {np.nanmax(np.abs(a[ok] - b[ok])) if ok.any() else None}，'
          f'只一邊有值 {(np.isfinite(a) ^ np.isfinite(b)).sum()}')
# 0050
e = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj'].sort_index()
eg = e.loc['2024-01-02':'2024-02-05']
print('    e50_spliced G01 段日數', len(eg), '；主日曆', len(mg), '；缺', list(mg.difference(eg.index).date))
e50_tsd = tw[tw['code'] == '0050'].set_index('date')['close'].sort_index()
x = pd.concat([e.loc['2023-12-01':'2024-03-01'].pct_change(), e50_tsd.loc['2023-12-01':'2024-03-01'].pct_change()], axis=1).dropna()
print('    0050 e50_spliced 日報酬 vs tsd 收盤日報酬（2023-12～2024-02，無除息）最大差', float((x.iloc[:, 0] - x.iloc[:, 1]).abs().max()), 'n', len(x))
em = e.reindex(master[(master >= '2007-12-31') & (master <= END)])
print('    e50_spliced 在主日曆 2007-12-31～2026-10-22 缺日', int(em.isna().sum()), list(em[em.isna()].index.date)[:10])

# ---------------- (3) B2 抽樣（凍結格持股）
tr = pd.read_csv(AG / 'mix02/trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
rng = np.random.default_rng(46)
pick = tr.iloc[rng.choice(len(tr), 12, replace=False)].sort_values('ent_date')
rows = []
for _, r in pick.iterrows():
    for d in (r['ent_date'], r['exit_date']):
        t = di[d]; j = ci[r['code']]
        if d >= T1:
            s = tw[(tw['date'] == d) & (tw['code'] == r['code'])]; src = 'tsd'
        else:
            s = aso[(aso['date'] == d) & (aso['code'] == r['code'])]; src = 'asoul'
        so, sc, sa = (float(s['open'].iloc[0]), float(s['close'].iloc[0]), float(s['amount'].iloc[0])) if len(s) else (np.nan,) * 3
        rows.append(dict(date=d.date(), code=r['code'], src=src, panel_open=O[t, j], src_open=so, panel_close=C[t, j], src_close=sc,
                         panel_amt=AMT[t, j], src_amt=sa))
b2 = pd.DataFrame(rows)
b2['ok'] = (np.isclose(b2.panel_open, b2.src_open, equal_nan=True) & np.isclose(b2.panel_close, b2.src_close, equal_nan=True)
            & np.isclose(b2.panel_amt, b2.src_amt, rtol=1e-6, equal_nan=True))
b2.to_csv(OUT / 'b2_price_sample.csv', index=False)
print(f'\n(3) B2 價格抽樣 {len(b2)} 個日期×代號（凍結格進出日）：一致 {int(b2.ok.sum())}／{len(b2)}')
print(b2.to_string(index=False))
# 月營收：tw_revenue.csv（研究用）vs revenue_raw/first（首次公布值，第二來源）
rv = pd.read_csv('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', dtype={'code': str}, parse_dates=['month'])
rv = rv[rv['market'] == 'sii']
RF = RAW / 'tsd_extra/revenue_raw/first'
rows = []
for _, r in pick.iterrows():
    for back in (1, 13):
        p = pd.Period(r['ent_date'], 'M') - back
        fs = glob.glob(str(RF / f'*/*/{p}_twse.csv.gz'))
        a = rv[(rv['code'] == r['code']) & (rv['month'] == p.to_timestamp())]['revenue_k_twd']
        b = np.nan
        if fs:
            x = pd.read_csv(fs[0], dtype={'stock_id': str})
            x = x[x['stock_id'] == r['code']]
            if len(x):
                b = float(x['當月營收'].iloc[0])
        rows.append(dict(code=r['code'], month=str(p), tw_revenue=float(a.iloc[0]) if len(a) else np.nan, first_print=b))
rvd = pd.DataFrame(rows); rvd['same'] = np.isclose(rvd.tw_revenue, rvd.first_print)
rvd.to_csv(OUT / 'b2_revenue_sample.csv', index=False)
print(f'    月營收抽樣 {len(rvd)} 個代號×月：tw_revenue＝首次公布 {int(rvd.same.sum())}；兩邊都有值 {int((rvd.tw_revenue.notna() & rvd.first_print.notna()).sum())}')
print(rvd.to_string(index=False))
# 5388 2012：asoul 沒有、panel 由 data_panel 補格
dp = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet', columns=['5388']).loc['2012-06-25':'2012-07-05']
print('    5388 data_panel close_raw 2012-06-25～07-05：', dp['5388'].round(2).tolist(), '；panel_cs 同期 C：', [float(C[di[d], ci['5388']]) for d in dp.index])
aso5388 = aso[aso['code'] == '5388']
print('    asoul 5388 列數', len(aso5388), '期間', (aso5388['date'].min(), aso5388['date'].max()) if len(aso5388) else None)
