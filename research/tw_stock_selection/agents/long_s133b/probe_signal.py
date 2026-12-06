#!/usr/bin/env python3
"""LONG-S133B 結構探查＋資料抽查（寫 PREREG 之前）：只看質押、事前申報資料與訊號列的覆蓋、日期落差，並抽 ≥10 筆對原始檔與第二張官方表；
不跑任何帳戶模擬、不算任何報酬。python3 -I -B probe_signal.py > probe_log.txt"""
import sys, time, csv, gzip
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'long_tool'))
import s133blong as S
import longtool as T

print('probe start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
P, U = T.panel(); RT = T.surge_rt('B2')
print('panel', P.T, 'x', P.N, 'first bt row', str(P.IDX[P.t0].date()), 'last', str(P.IDX[-1].date()))
ks = {}
for sh in range(4):
    sg = T.s10lib.make_signal_s10(P, U, RT, shift=sh)
    ks[sh] = [x['k'] for x in sg['info']]
    print('shift', sh, 'signal rows', len(ks[sh]), 'first', str(P.IDX[ks[sh][0]].date()), 'last', str(P.IDX[ks[sh][-1]].date()))
    del sg
raw = S.load_raw_long()
i130, pdx = raw['i130'], raw['pd']
print('files', {k: (v[0], v[-1], len(v)) for k, v in raw['files'].items()})
print('irb130 sii rows', len(i130), 'data_ym', str(i130['ym'].min()), '->', str(i130['ym'].max()), 'n months', i130['ym'].nunique(),
      'dup (ym,stock)', int(i130.duplicated(['ym', 'stock_id']).sum()))
pm = sorted(i130['ym'].unique()); print('  months consecutive:', all((b - a).n == 1 for a, b in zip(pm[:-1], pm[1:])))
lag = (i130.groupby('ym')['published'].max() - i130.groupby('ym')['ym'].first().dt.to_timestamp(how='end').dt.normalize()).dt.days
print('  published - data month end (days), by year: min/median/max')
for y, g in lag.groupby(lag.index.year):
    print('   ', y, int(g.min()), float(g.median()), int(g.max()))
print('  published unique per ym (max):', int(i130.groupby('ym')['published'].nunique().max()))
print('  ds_pledged_pct describe:', i130['ds_pledged_pct'].describe().round(3).to_dict())
print('predeclare sii market-trade rows', len(pdx), 'declare', pdx['declare_date'].min().date(), '->', pdx['declare_date'].max().date())
print('  rows per year:', pdx.groupby(pdx['declare_date'].dt.year).size().to_dict())
print('  method counts:', pdx['method'].value_counts().to_dict())
print('  shares==0 (blank) rows:', int((pdx['shares'] == 0).sum()))
allk = sorted(set(k for v in ks.values() for k in v))
chips, meta = S.build_chips_long(P, allk, raw)
print('chips rows', len(chips))
bad = [m for m in meta.values() if not ((m['pl_pub'] is None or m['pl_pub'] < m['date']) and (m['pd_last'] is None or m['pd_last'] < m['date'])
                                        and (m['fh_e1'] is None or m['fh_e1'] < m['date']))]
print('PIT violations:', len(bad))
print('coverage among universe U[k] at shift-0 signal rows, by year:')
rows = []
for k in ks[0]:
    u = U[k]; c = chips[k]
    rows.append(dict(y=P.IDX[k].year, plv=float(np.isfinite(c['PLV'][u]).mean()), pch=float(np.isfinite(c['PCH'][u]).mean()),
                     pdp=float(np.isfinite(c['PDPCT90'][u]).mean()), pd30_any=int((c['PD30'][u] > 0).sum()), pd90_any=int((c['PD90'][u] > 0).sum()),
                     plv40=int((c['PLV'][u] >= 40).sum()), plv60=int((c['PLV'][u] >= 60).sum()), pch10=int((c['PCH'][u] >= 10).sum()),
                     pdp05=int((c['PDPCT90'][u] >= 0.5).sum()), nu=int(u.sum()),
                     pl_gap=(P.IDX[k] - pd.Timestamp(meta[k]['pl_pub'])).days if meta[k]['pl_pub'] else None,
                     pl_age=(pd.Period(P.IDX[k], 'M') - pd.Period(meta[k]['pl_ym'], 'M')).n if meta[k]['pl_ym'] else None))
R = pd.DataFrame(rows)
print(R.groupby('y').agg(n=('plv', 'size'), nu=('nu', 'mean'), plv=('plv', 'mean'), pch=('pch', 'mean'), pdp=('pdp', 'mean'),
                         pd30_any=('pd30_any', 'mean'), pd90_any=('pd90_any', 'mean'), plv40=('plv40', 'mean'), plv60=('plv60', 'mean'),
                         pch10=('pch10', 'mean'), pdp05=('pdp05', 'mean'), pl_gap_min=('pl_gap', 'min'), pl_gap_max=('pl_gap', 'max'),
                         pl_age_min=('pl_age', 'min'), pl_age_max=('pl_age', 'max')).round(3).to_string())
print('first shift-0 rows meta:', [meta[k] for k in ks[0][:2]])
print('rows with PLV all-NaN:', [meta[k]['date'] for k in allk if not np.isfinite(chips[k]['PLV']).any()])
print('rows with PCH all-NaN:', [meta[k]['date'] for k in allk if not np.isfinite(chips[k]['PCH']).any()])
print('rows where PCH prev-month published not before signal date:', sum(1 for k in allk if np.isfinite(chips[k]['PCH']).any() and not meta[k]['pch_prev_pub_before']))

# ================================================================ 資料抽查（≥10 筆，對原始檔逐行；另對第二張官方表）
print('\n=== 抽查 A：訊號值 → 原始 irb130 CSV 列（csv 模組直接讀 gz，不經 pandas），並驗 ds_pledged_pct＝累計設定÷持有 ===')
rng = np.random.default_rng(20261206)
def raw_rows(path, key):
    out = []
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            if (r['market'], r['stock_id'], r['data_ym']) == key:
                out.append(r)
    return out
META = S.META
okA = 0
for i in range(12):
    k = int(rng.choice(ks[0])); u = np.flatnonzero(U[k] & np.isfinite(chips[k]['PCH']))
    j = int(rng.choice(u)); code = str(P.COLS[j]); ym = pd.Period(meta[k]['pl_ym'], 'M')
    r1 = raw_rows(META / f'insider_holding/irb130_{ym.year}.csv.gz', ('sii', code, str(ym)))
    y0 = ym - 3
    r0 = raw_rows(META / f'insider_holding/irb130_{y0.year}.csv.gz', ('sii', code, str(y0)))
    i110 = raw_rows(META / f'insider_holding/irb110_{ym.year}.csv.gz', ('sii', code, str(ym)))
    a = r1[0]; b = r0[0]
    calc = round(float(a['ds_pledged_cum']) / float(a['ds_shares']) * 100, 2) if float(a['ds_shares']) > 0 else 0.0
    m1 = abs(float(a['ds_pledged_pct']) - chips[k]['PLV'][j]) < 1e-9
    m2 = abs(float(a['ds_pledged_pct']) - float(b['ds_pledged_pct']) - chips[k]['PCH'][j]) < 1e-9
    m3 = abs(calc - float(a['ds_pledged_pct'])) <= 0.011
    m4 = (len(i110) == 1 and i110[0]['ds_shares'] == a['ds_shares'])
    m5 = a['published'] < meta[k]['date']
    okA += all([m1, m2, m3, m4, m5, len(r1) == 1, len(r0) == 1])
    print(f'  {meta[k]["date"]} {code} 用 {ym}（發布 {a["published"]}）PLV={chips[k]["PLV"][j]:.2f} 原檔 ds_pledged_pct={a["ds_pledged_pct"]} '
          f'累計設定 {a["ds_pledged_cum"]}／持有 {a["ds_shares"]}＝{calc}；PCH={chips[k]["PCH"][j]:.2f}（{y0} 原檔 {b["ds_pledged_pct"]}）；'
          f'IRB110 同月持有 {i110[0]["ds_shares"] if i110 else None} → {"一致" if all([m1, m2, m3, m4, m5]) else "不一致"}')
print('  抽查 A 一致', okA, '/ 12')

print('\n=== 抽查 B：IRB190 質權設定事件（insider_monthly，≥100 萬股，第二張官方表）同公司同月加總 ≤ irb130 ds_pledge_set（上市、2008 起抽 12 筆）===')
ev = pd.read_csv(META / 'insider_monthly/insider_pledge_set.csv.gz', dtype={'stock_id': str})
print('  欄位', list(ev.columns))
ev = ev[(ev['market'] == 'sii') & (ev['data_ym'] >= '2008-01')]
g = ev.groupby(['data_ym', 'stock_id'])['shares'].sum().reset_index()
smp = g.sample(12, random_state=20261206)
i130k = i130.assign(data_ym=i130['data_ym'].astype(str)).set_index(['data_ym', 'stock_id'])
okB = 0
for _, r in smp.iterrows():
    x = i130k.loc[(r['data_ym'], r['stock_id'])] if (r['data_ym'], r['stock_id']) in i130k.index else None
    ok = x is not None and r['shares'] <= x['ds_pledge_set']
    okB += bool(ok)
    print(f'  {r["data_ym"]} {r["stock_id"]} 事件設定合計 {int(r["shares"]):,} ≤ irb130 本月設定 {int(x["ds_pledge_set"]) if x is not None else None:,}；irb130 質押比 {x["ds_pledged_pct"] if x is not None else None} → {"成立" if ok else "不成立"}')
allB = g.merge(i130.assign(data_ym=i130['data_ym'].astype(str))[['data_ym', 'stock_id', 'ds_pledge_set']], on=['data_ym', 'stock_id'], how='left')
print('  抽查 B 成立', okB, '/ 12；全部上市 2008 起事件（同月加總）', len(allB), '筆，找不到 irb130 列', int(allB['ds_pledge_set'].isna().sum()),
      '，≤ 成立', int((allB['shares'] <= allB['ds_pledge_set']).sum()))

print('\n=== 抽查 C：事前申報（市場交易類、上市）原始 CSV 列 → 訊號 PD30／PD90／PDPCT90 重算（12 個 訊號列×代號，挑 PD90>0 的）===')
okC = 0
FIraw = raw['fh']
for i in range(12):
    k = int(rng.choice(ks[0])); cand = np.flatnonzero(U[k] & (chips[k]['PD90'] > 0))
    j = int(rng.choice(cand)); code = str(P.COLS[j]); D = P.IDX[k]
    rows_ = []
    for y in sorted({(D - pd.Timedelta(days=90)).year, D.year}):
        with gzip.open(META / f'insider_predeclare/insider_predeclare_{y}.csv.gz', 'rt', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r['market'] == 'sii' and r['stock_id'] == code and r['method'] and all(x in S.MKT_TRADE for x in r['method'].split('+')):
                    dd = pd.Timestamp(r['declare_date'])
                    if D - pd.Timedelta(days=90) <= dd < D:
                        rows_.append(r)
    n30 = sum(1 for r in rows_ if pd.Timestamp(r['declare_date']) >= D - pd.Timedelta(days=30))
    shs = sum(float(r['shares'] or 0) for r in rows_)
    e1 = pd.Timestamp(meta[k]['fh_e1']); iss = FIraw[(FIraw['date'] == e1) & (FIraw['stock_id'] == code)]['issued_shares']
    pct = shs / float(iss.iloc[0]) * 100 if len(iss) else float('nan')
    ok = (n30 == chips[k]['PD30'][j]) and (len(rows_) == chips[k]['PD90'][j]) and abs(pct - chips[k]['PDPCT90'][j]) < 1e-9
    okC += bool(ok)
    print(f'  {D.date()} {code}: 原檔 90 天內 {len(rows_)} 筆（30 天內 {n30}）方式 {[r["method"] for r in rows_][:4]} 股數合計 {shs:,.0f}，'
          f'外資檔 {e1.date()} 發行股數 {float(iss.iloc[0]) if len(iss) else None:,.0f} → {pct:.4f}% ；訊號 PD30={chips[k]["PD30"][j]:.0f} PD90={chips[k]["PD90"][j]:.0f} '
          f'PDPCT90={chips[k]["PDPCT90"][j]:.4f} → {"一致" if ok else "不一致"}')
print('  抽查 C 一致', okC, '/ 12')

print('\n=== 抽查 D：事前申報（一般交易、≥100 萬股、上市）對 IRB 轉讓事件（insider_monthly/insider_transfer，事後月報，第二張官方表）：申報月或後 2 個月內同公司有轉讓事件 ===')
tr = pd.read_csv(META / 'insider_monthly/insider_transfer.csv.gz', dtype={'stock_id': str})
print('  欄位', list(tr.columns))
tr = tr[tr['market'] == 'sii']; trs = set(zip(tr['data_ym'], tr['stock_id']))
big = pdx[(pdx['shares'] >= 1e6) & (pdx['declare_date'] >= '2008-01-01') & (pdx['declare_date'] <= '2026-07-31')].copy()
big['ym'] = big['declare_date'].dt.to_period('M')
def hit(r):
    return any((str(r['ym'] + d), r['stock_id']) in trs for d in (0, 1, 2))
big['hit'] = big.apply(hit, axis=1)
smp = big.sample(12, random_state=20261206)
for _, r in smp.iterrows():
    print(f'  {r["declare_date"].date()} {r["stock_id"]} {r["method"]} {int(r["shares"]):,} 股 → 轉讓事件 {"有" if r["hit"] else "無"}')
print('  抽查 D 有對應', int(smp['hit'].sum()), '/ 12；全部 2008-01～2026-07 一般交易類 ≥100 萬股申報', len(big), '筆，有對應', int(big['hit'].sum()),
      f'（{big["hit"].mean():.1%}；申報不一定成交、事件表只收 ≥100 萬股，兩者不必一一對應）')
print('probe end', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
