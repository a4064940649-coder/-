#!/usr/bin/env python3
"""MON-38 m05：(1) SOX／NDX best 收盤抽 ≥10 筆對第二來源（SOX：sina by_source、FinMind 2016Q1 樣本；NDX：FRED、sina），抽的是 NDX_K5／SOX 訊號實際用到的美股日；
(2) 費半 2014-01 前只有鉅亨：與 NDX 日報酬殘差的離群日數（可疑收盤代理）；
(3) B4 三個事件（除權息、減資、停牌）在 NDX_K5 持有期間的估值：引擎含息報酬 vs 原始收盤＋官方參考價手算。python3 -I -B m05_data.py"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mlib38 as M

H = Path(__file__).resolve().parent; NEW = H.parent
BS = M.RAW / 'ext_usmkt/tables/by_source'
rd = lambda f: pd.read_csv(BS / f, usecols=['date', 'close']).dropna().assign(date=lambda d: pd.to_datetime(d['date'])).set_index('date')['close']
best = {s: M.us_closes(s) for s in ('SOX', 'NDX')}
src = {'SOX': {'sina': rd('SOX__sina.csv.gz'), 'cnyes': rd('SOX__cnyes.csv.gz')}, 'NDX': {'sina': rd('NDX__sina.csv.gz'), 'fred': rd('NDX__fred.csv.gz'), 'cnyes': rd('NDX__cnyes.csv.gz')}}
fm = json.loads((M.AG / 'data01_source_map/samples/finmind_USStockPrice_SOX_2016Q1.json').read_text())['data']
src['SOX']['finmind'] = pd.Series({pd.Timestamp(x['date']): x['Close'] for x in fm})
tr = pd.read_csv(NEW / 'trades_main.csv.gz', parse_dates=['sig_date'])
al = pd.read_csv(M.RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', dtype=str).set_index('tw_date')
rows = []
rng = np.random.default_rng(380)
for ser, cell in (('SOX', 'SOX_K5'), ('NDX', 'NDX_K5')):
    sd = tr[tr['cell'] == cell]['sig_date'].drop_duplicates()
    sd = sd.sample(10, random_state=38).tolist()
    extra = [pd.Timestamp('2016-02-15'), pd.Timestamp('2016-03-01')] if ser == 'SOX' else [pd.Timestamp('2008-10-14'), pd.Timestamp('2010-05-07')]
    for d in sd + extra:
        dd = d.strftime('%Y-%m-%d')
        if dd not in al.index:
            continue
        uc = pd.Timestamp(al.loc[dd, 'us_close_date'])
        r = dict(series=ser, tw_sig_date=dd, us_close_date=str(uc.date()), best=float(best[ser].get(uc, np.nan)))
        for k, s in src[ser].items():
            r[k] = float(s.get(uc, np.nan))
        others = [r[k] for k in src[ser] if k != 'cnyes' and np.isfinite(r[k])]
        r['second_source_rel_diff'] = (max(abs(o / r['best'] - 1) for o in others) if others else None)
        rows.append(r)
df = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 20)
print(df.to_string(index=False))
df.to_csv(H / 'm05_us_sample.csv', index=False)
# 全期 best 與第二來源（2007-01～2026-10 用到的範圍）
full = {}
for ser in ('SOX', 'NDX'):
    b = best[ser]['2006-12-01':'2026-10-22']
    for k, s in src[ser].items():
        x = pd.concat([b, s], axis=1, join='inner').dropna()
        if len(x):
            rel = (x.iloc[:, 1] / x.iloc[:, 0] - 1).abs()
            full[f'{ser}~{k}'] = dict(n=len(x), first=str(x.index[0].date()), share_le_0p1pct=float((rel <= 0.001).mean()), max_rel=float(rel.max()))
    full[f'{ser}_source_mix_2007_2026'] = pd.read_csv(M.RAW / f'ext_usmkt/tables/best/{ser}.csv.gz', parse_dates=['date']).set_index('date')['2006-12-01':'2026-10-22']['source'].value_counts().to_dict()
print(json.dumps(full, ensure_ascii=False, indent=1))
# 費半 2014 前：與 NDX 日報酬殘差離群
s = best['SOX']; n = best['NDX']
x = pd.concat([s.pct_change(), n.pct_change()], axis=1, join='inner').dropna()['2006-01-01':'2026-10-22']; x.columns = ['sox', 'ndx']
pre = x[:'2014-01-15']; post = x['2014-01-16':]
def outl(z):
    bb = np.polyfit(z['ndx'], z['sox'], 1); e = z['sox'] - np.polyval(bb, z['ndx'])
    return dict(n=len(z), beta=float(bb[0]), resid_sd=float(e.std()), n_gt_4sd=int((e.abs() > 4 * e.std()).sum()), corr=float(z.corr().iloc[0, 1]))
sox_q = dict(pre2014=outl(pre), post2014=outl(post))
print('費半殘差', sox_q)
# B4：三個事件
P = M.load_price(); IDX = P['IDX']; ci = P['ci']
my = pd.read_csv(H / 'm02_trades_NDX_K5.csv.gz', dtype={'code': str})
XR = P['XR']; C = P['C']; O = P['O']; REF = P['REF']; R = P['R']; CF = P['lastC']
ev = []
# (a) 除權息：持有期間有 TWT49U 事件
for r in my.itertuples():
    j = ci[r.code]; e, xx = int(r.et), int(r.xt)
    k = [d for d in range(e + 1, xx) if np.isfinite(XR[d, j])]
    if k and r.why == 'time' and len(ev) < 2:
        d = k[0]
        ev.append(dict(kind='除權息', code=r.code, date=str(IDX[d].date()), prevC=float(CF[d - 1, j]), twt49u_ref=float(XR[d, j]), close=float(C[d, j]),
                       engine_R=float(R[d, j]), raw_px_change=float(C[d, j] / CF[d - 1, j] - 1), R_eq_close_over_ref=bool(abs(R[d, j] - (C[d, j] / XR[d, j] - 1)) < 1e-9)))
# (b) 減資：自 twse_reduce 原始檔找持有期間事件
rdx = pd.read_csv(M.RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}); rdx['date'] = pd.to_datetime(rdx['date'])
for r in my.itertuples():
    q = rdx[(rdx['code'] == r.code) & (rdx['date'] > pd.Timestamp(r.ent_date)) & (rdx['date'] < pd.Timestamp(r.exit_date))]
    if len(q):
        d = int(np.where(IDX == q['date'].iloc[0])[0][0]); j = ci[r.code]
        ev.append(dict(kind='減資恢復買賣', code=r.code, date=str(IDX[d].date()), prevC=float(CF[d - 1, j]), reduce_ref=float(pd.to_numeric(q['ref_price'].iloc[0], errors='coerce')),
                       close=float(C[d, j]), engine_R=float(R[d, j]), raw_px_change=float(C[d, j] / CF[d - 1, j] - 1)))
        break
# (c) 停牌：持有期間有無成交日
for r in my.itertuples():
    j = ci[r.code]; e, xx = int(r.et), int(r.xt)
    k = [d for d in range(e + 1, xx) if not P['traded'][d, j]]
    if len(k) >= 3:
        d = k[0]; dn = next(dd for dd in range(d, xx + 1) if P['traded'][dd, j])
        ev.append(dict(kind='停牌', code=r.code, halt_first=str(IDX[d].date()), n_halt_days=len(k), resume=str(IDX[dn].date()), R_on_halt_days=[float(R[dd, j]) for dd in k[:5]],
                       resume_R=float(R[dn, j]), resume_close_over_last=float(C[dn, j] / CF[d - 1, j] - 1)))
        break
for e_ in ev:
    print('B4', e_)
(H / 'm05_out.json').write_text(json.dumps(dict(sample=rows, full=full, sox_quality=sox_q, b4=ev), ensure_ascii=False, indent=1, default=float))
