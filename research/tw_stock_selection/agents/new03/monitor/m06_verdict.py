#!/usr/bin/env python3
"""MON-38 m06：自寫引擎重跑 6 主格（嚴）→ 選格；K1～K5；DSR；D4（選中格與 D2 各 4 組）引擎實跑；與 SURGE／0050 相關、50/50 合併；面板天數 4,869／4,865。
不 import uslib／run.py／longlib。python3 -I -B m06_verdict.py"""
import sys, json, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mlib38 as M, mlib38_data as MD

H = Path(__file__).resolve().parent; NEW = H.parent
res = json.loads((NEW / 'results.json').read_text())
P = M.load_price(); E50 = M.load_0050(P); U, _ = M.universe(P); IDX = P['IDX']
z = np.load(H / 'm02_cache.npz')
uN, uS = z['u_NDX'], z['u_SOX']
out = {}
# 面板天數
zz = np.load(MD.CACHE / 'panel_cs.npz'); ii = pd.DatetimeIndex(zz['IDX'])
out['panel_days'] = dict(all=len(ii), first=str(ii[0].date()), last=str(ii[-1].date()), le_1022=int((ii <= '2026-10-22').sum()), before_2008=int((ii < '2008-01-01').sum()))
print('面板', out['panel_days'])
# 6 主格
LK = {}
for ser, u in (('SOX', uS), ('NDX', uN)):
    b, c, n = M.link(P, u); cp, _ = M.pctrank(c, U); LK[ser] = (b, cp, u)
cells = {f'{s}_K{k}': (s, k) for s in ('SOX', 'NDX') for k in (5, 10, 20)}
mine = {}; NAV = {}; TR = {}; SG = {}
for name, (ser, K) in cells.items():
    b, cp, u = LK[ser]
    S, KK, *_ = M.signals(P, U, b, cp, u, K); SG[name] = (S, KK)
    nav, tr, cnt = M.run(P, E50, S, KK)
    NAV[name] = nav; TR[name] = tr
    st = {w: M.stats(nav, *getattr(M, w)) for w in ('TRAIN', 'VALID', 'FULL')}
    ntr = int(((tr['ent_date'] >= '2008-01-01') & (tr['ent_date'] <= '2019-04-30')).sum())
    mine[name] = dict(train_sharpe=st['TRAIN']['sharpe'], train_CAGR=st['TRAIN']['CAGR'], valid_CAGR=st['VALID']['CAGR'], full_CAGR=st['FULL']['CAGR'], train_trades=ntr,
                      d_sharpe=st['TRAIN']['sharpe'] - res['selection']['train_sharpe'][name], d_trades=ntr - res['selection']['train_trades'][name])
    print(name, {k: round(v, 5) for k, v in mine[name].items()})
elig = [k for k, v in mine.items() if v['train_trades'] >= 60]
ch = sorted(elig, key=lambda k: (-mine[k]['train_sharpe'], -mine[k]['train_CAGR']))[0]
out['six'] = mine; out['chosen_mine'] = ch
print('自寫選格：', ch, '（研究員', res['selection']['chosen'], '）')
# 0050
e50 = pd.Series(E50[0], index=IDX).loc[M.T_START:]; e50 = e50 / e50.iloc[0] * 1e7
e = {w: M.stats(e50, *getattr(M, w)) for w in ('TRAIN', 'VALID', 'FULL')}
nav = NAV[ch]; tr = TR[ch]
r = {w: M.stats(nav, *getattr(M, w)) for w in ('TRAIN', 'VALID', 'FULL')}
nav2, tr2, _ = M.run(P, E50, SG[ch][0], SG[ch][1], cm=2.0)
r2 = M.stats(nav2, *M.VALID)
v = tr[tr['ent_date'] >= '2019-05-01']
tot = v['pnl'].sum(); top10 = v['pnl'].nlargest(10).sum()
K = dict(K1=(r['VALID']['CAGR'], e['VALID']['CAGR'], r['VALID']['CAGR'] > e['VALID']['CAGR']),
         K2=(r2['CAGR'] - e['VALID']['CAGR'], r2['CAGR'] - e['VALID']['CAGR'] > 0),
         K3=(r['VALID']['MDD'], e['VALID']['MDD'], r['VALID']['MDD'] >= e['VALID']['MDD'] - 0.05),
         K4=(r['VALID']['dsr'], r['VALID']['dsr'] >= 0.95),
         K5=(len(v), tot, top10, top10 / tot, tot > 0 and top10 / tot <= 0.5, v['ret'].nlargest(10).sum() / v['ret'].sum()))
out['K'] = K; out['e50'] = e
print('0050', {w: (round(x['CAGR'] * 100, 3), round(x['MDD'] * 100, 2), round(x['sharpe'], 3)) for w, x in e.items()})
print('K1～K5（自算）', K)
print('DSR 自算 vs results：驗證', r['VALID']['dsr'], res['cells'][ch]['valid']['dsr'], '訓練', r['TRAIN']['dsr'], res['cells'][ch]['train']['dsr'])
# 前 10 大明細（驗證段）
t10 = v.nlargest(10, 'pnl')[['code', 'ent_date', 'exit_date', 'ret', 'pnl', 'why']]
print(t10.to_string(index=False))
out['top10_valid'] = t10.astype(str).to_dict('records')
tt = tr[(tr['ent_date'] >= '2008-01-01') & (tr['ent_date'] <= '2019-04-30')]
out['train_top10_share'] = float(tt['pnl'].nlargest(10).sum() / tt['pnl'].sum())
print('訓練段前 10 占比', out['train_top10_share'])
yr = tr.groupby(pd.to_datetime(tr['ent_date']).dt.year)['pnl'].sum() / 1e4
print('逐年進場損益（萬）', yr.round(0).astype(int).to_dict()); out['yearly_pnl_wan'] = yr.round(1).to_dict()
# D4 實跑
d4 = {}
_, trD2, _ = M.run(P, E50, *M.signals(P, U, LK['NDX'][0], LK['NDX'][1], uN, 5, beta0=True)[:2])
SD2 = M.signals(P, U, LK['NDX'][0], LK['NDX'][1], uN, 5, beta0=True)[:2]
T_, N_ = P['C'].shape
for lab, (sg, trx) in (('chosen', (SG[ch], tr)), ('D2_beta0', (SD2, trD2))):
    vv = trx[trx['ent_date'] >= '2019-05-01']
    for by in ('pnl', 'ret'):
        for k in (5, 10):
            top = vv.sort_values(by, ascending=False).head(k)
            Mb = np.zeros((T_, N_), bool)
            for j, a, bq in zip(top['j'], top['et'], top['xt']):
                Mb[max(int(a) - 1, 0):int(bq), int(j)] = True
            nb, _, _ = M.run(P, E50, sg[0], sg[1], ban=Mb)
            w = M.stats(nb, *M.VALID); f = M.stats(nb, *M.FULL)
            key = f'{lab}_ban_top{k}_{by}'
            d4[key] = dict(valid=w['CAGR'], full=f['CAGR'], d_valid_pp=(w['CAGR'] - res['D4'][key]['valid_CAGR']) * 100, d_full_pp=(f['CAGR'] - res['D4'][key]['full_CAGR']) * 100)
            print('D4', key, {k_: round(x, 5) for k_, x in d4[key].items()})
out['D4'] = d4
# 相關與 50/50
sg_ = pd.read_csv(M.AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC'].reindex(IDX[IDX >= M.T_START]).dropna()
def cw(a, b_):
    o = {}
    for lab, (x0, x1) in (('train', M.TRAIN), ('valid', M.VALID), ('full', M.FULL)):
        ra = a.pct_change(); rb = b_.reindex(a.index).pct_change()
        m = (ra.index >= pd.Timestamp(x0 + '-01')) & (ra.index <= pd.Period(x1, 'M').to_timestamp(how='end'))
        o[lab] = float(pd.concat([ra[m], rb[m]], axis=1).dropna().corr().iloc[0, 1])
    return o
out['corr_surge'] = {k: cw(NAV[k], sg_) for k in NAV}; out['corr_surge']['0050'] = cw(e50, sg_)
out['corr_e50'] = {k: cw(NAV[k], e50) for k in NAV}
print('與 SURGE 相關（選中）', out['corr_surge'][ch], '6 格全期', [round(out['corr_surge'][k]['full'], 3) for k in cells], '0050', out['corr_surge']['0050'])
print('與 0050 相關（選中）', out['corr_e50'][ch], '6 格全期', [round(out['corr_e50'][k]['full'], 3) for k in cells])
ra = nav.pct_change(); rb = sg_.pct_change()
x = pd.concat([ra, rb], axis=1).dropna(); cb = (1 + 0.5 * x.iloc[:, 0] + 0.5 * x.iloc[:, 1]).cumprod()
cb_res = pd.concat([pd.Series([1.0], index=[nav.index[0]]), cb])           # 研究員口徑（起點 12-31，但 01-02 這天兩邊都沒有報酬）
x2 = pd.concat([ra, rb.reindex(ra.index).fillna(0.0)], axis=1).iloc[1:]     # 替代口徑：01-02 選中格報酬計入（SURGE 當日 0）
cb_alt = pd.concat([pd.Series([1.0], index=[nav.index[0]]), (1 + 0.5 * x2.iloc[:, 0] + 0.5 * x2.iloc[:, 1]).cumprod()])
sgn = sg_ / sg_.iloc[0]
out['combo'] = {lab: {w: M.stats(s_, *getattr(M, w)) for w in ('TRAIN', 'VALID', 'FULL')} for lab, s_ in (('research_way', cb_res), ('alt_incl_0102', cb_alt), ('surge_alone', sgn))}
for lab, d_ in out['combo'].items():
    print('50/50', lab, {w: (round(x_['CAGR'] * 100, 2), round(x_['MDD'] * 100, 2), round(x_['sharpe'], 3)) for w, x_ in d_.items()})
ex1 = nav.pct_change() - e50.pct_change(); ex2 = sg_.pct_change() - e50.reindex(sg_.index).pct_change()
out['excess_corr'] = float(pd.concat([ex1, ex2], axis=1).dropna().corr().iloc[0, 1]); print('超額相關', out['excess_corr'])
(H / 'm06_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
