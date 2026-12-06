#!/usr/bin/env python3
"""MON-34：判定重算（K1～K5、選格）、K5 報酬率口徑、SURGE 相關與 50/50 合併、DSR（N＝4475／4498）、F／V 訊號獨立重算＋F_M40／V_M40 淨值。
python3 -I -B m06_verdict.py"""
import json, sys, glob
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import mlib as M
res = json.load(open(HERE.parent / 'results.json'))
nv = pd.read_csv(HERE.parent / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
tr = pd.read_csv(HERE.parent / 'trades_main.csv.gz', dtype={'code': str}, parse_dates=['sig_date', 'ent_date', 'exit_date'])
out = {}
W = dict(train=('2014-05', '2018-12'), valid=('2019-01', '2026-10'), full=('2014-05', '2026-10'))
# 選格
tbl = {}
for c in res['cells']:
    s = M.stats(nv[c], *W['train']); x = tr[(tr.cell == c) & (tr.ent_date >= '2014-05-01') & (tr.ent_date <= '2018-12-31')]
    tbl[c] = dict(train_SR=s['sharpe'], train_CAGR=s['CAGR'], train_n=len(x))
el = {k: v for k, v in tbl.items() if v['train_n'] >= 60}
ch = sorted(el, key=lambda k: (-el[k]['train_SR'], -el[k]['train_CAGR']))[0]
out['selection'] = dict(table=tbl, chosen=ch, orig=res['selection']['chosen'])
# K1～K5
v = M.stats(nv[ch], *W['valid']); v2 = M.stats(nv[ch + '_x2'], *W['valid']); b = M.stats(nv['0050'], *W['valid'])
x = tr[(tr.cell == ch) & (tr.ent_date >= '2019-01-01') & (tr.ent_date <= '2026-10-31')].copy()
pn = x.pnl.sort_values(ascending=False)
K = dict(K1=(v['CAGR'], b['CAGR'], v['CAGR'] > b['CAGR']), K2=(v2['CAGR'] - b['CAGR'], v2['CAGR'] - b['CAGR'] > 0),
         K3=(v['MDD'], b['MDD'], v['MDD'] * 100 >= b['MDD'] * 100 - 5),
         K4_4475=(M.dsr(v['sharpe'], v['n'], 4475, v['skew'], v['kurt']),), K4_4498=(M.dsr(v['sharpe'], v['n'], 4498, v['skew'], v['kurt']),),
         K5=(pn.sum(), pn.iloc[:10].sum() / pn.sum(), pn.sum() > 0 and pn.iloc[:10].sum() / pn.sum() <= 0.5))
out['K'] = K
# K5 報酬率口徑：(a) 前 10 大報酬率之和 ÷ 全部報酬率之和；(b) 每筆等額 1 元（報酬率）口徑；(c) 前 10 筆（按 pnl）的進場年
r = x.ret.sort_values(ascending=False)
out['K5_ret_basis'] = dict(n=len(x), sum_ret=float(r.sum()), top10_ret_sum=float(r.iloc[:10].sum()), top10_share_ret=float(r.iloc[:10].sum() / r.sum()),
                           top10_by_ret=x.nlargest(10, 'ret')[['code', 'ent_date', 'ret']].astype(str).values.tolist(),
                           top10_by_pnl=x.nlargest(10, 'pnl')[['code', 'ent_date', 'ret', 'pnl']].astype(str).values.tolist(),
                           mean_ret_by_entry_year=x.groupby(x.ent_date.dt.year)['ret'].agg(['count', 'mean', 'sum']).round(4).reset_index().values.tolist(),
                           pnl_by_entry_year=x.groupby(x.ent_date.dt.year)['pnl'].sum().round(0).to_dict(),
                           share_ret_ex2026=None)
xx = x[x.ent_date.dt.year < 2026]; r2 = xx.ret.sort_values(ascending=False)
out['K5_ret_basis']['valid_ex2026'] = dict(n=len(xx), sum_ret=float(r2.sum()), top10_share_ret=float(r2.iloc[:10].sum() / r2.sum()),
                                           pnl_sum=float(xx.pnl.sum()), top10_share_pnl=float(xx.pnl.nlargest(10).sum() / xx.pnl.sum()) if xx.pnl.sum() > 0 else None)
# 驗證段扣 2026 的年化（描述）
nav = nv[ch].dropna(); s = nav['2018-12-28':'2025-12-31']; e = nv['0050']['2018-12-28':'2025-12-31']
out['valid_2019_2025_CAGR'] = dict(strat=float((s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1), e50=float((e.iloc[-1] / e.iloc[0]) ** (245 / (len(e) - 1)) - 1))
# SURGE
sg = pd.read_csv(M.AG / 'long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC']
sg = sg.reindex(nav.index)
out['surge_navs_equal_navmain'] = float((sg / sg.iloc[0] - nv['SURGE_v3'] / nv['SURGE_v3'].iloc[0]).abs().max())
rs, rc = sg.pct_change(), nav.pct_change()
cor = {}
for k, (a, bb) in W.items():
    m = (rc.index >= pd.Timestamp(a + '-01')) & (rc.index <= pd.Period(bb, 'M').to_timestamp(how='end'))
    cor[k] = float(pd.concat([rc[m], rs[m]], axis=1).dropna().corr().iloc[0, 1])
out['corr_E_M40_SURGE'] = cor; out['corr_orig'] = res['surge_corr'][ch]['corr_daily']
combo = (1 + 0.5 * rc.fillna(0) + 0.5 * rs.fillna(0)).cumprod() * 1e6
sgn = sg / sg.iloc[0] * 1e6
out['combo'] = dict(full=M.stats(combo, *W['full']), valid=M.stats(combo, *W['valid']), surge_full=M.stats(sgn, *W['full']), surge_valid=M.stats(sgn, *W['valid']))
out['combo_orig'] = dict(full=res['surge_combo']['combo']['full']['CAGR'], valid=res['surge_combo']['combo']['valid']['CAGR'], valid_mdd=res['surge_combo']['combo']['valid']['maxDD'],
                         surge_valid=res['surge_combo']['surge']['valid']['CAGR'], surge_full=res['surge_combo']['surge']['full']['CAGR'], surge_valid_mdd=res['surge_combo']['surge']['valid']['maxDD'])
# DSR 其他格（N＝4498）
out['dsr_4498'] = {c: M.dsr(*(lambda s: (s['sharpe'], s['n'], 4498, s['skew'], s['kurt']))(M.stats(nv[c], *W['valid']))) for c in res['cells']}
# F／V 獨立重算
P = M.load_price(); E50 = M.load_0050(P); U, _ = M.universe(P)
FO, TR, f0 = M.load_inst(P)
fh = pd.concat([pd.read_csv(f, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares']) for f in sorted(glob.glob(str(M.RAW / 'ext_ownership/upstream_tsd/data/meta/foreign_holding/foreign_holding_*.csv.gz')))])
fh = fh[(fh.market == 'twse') & fh.stock_id.isin(P['ci']) & (fh.issued_shares > 0)]; fh['date'] = pd.to_datetime(fh['date'])
wide = fh.drop_duplicates(['date', 'stock_id'], keep='last').pivot(index='date', columns='stock_id', values='issued_shares').reindex(columns=P['COLS'])
wide.index = wide.index + pd.Timedelta(days=1)    # 嚴格早於：快照日次日起可用
SH = wide.reindex(P['IDX'].union(wide.index)).ffill().reindex(P['IDX']).values
r = lambda a, n: pd.DataFrame(a).rolling(n).sum().values
G = P['G']; ma20 = pd.DataFrame(G).rolling(20).mean().values; ma60 = pd.DataFrame(G).rolling(60).mean().values
av20 = (pd.Series((P['IDX'] >= f0).astype(float)).rolling(20).sum().values >= 20)[:, None]
with np.errstate(invalid='ignore', divide='ignore'):
    fr = r(FO, 20) / SH
    SF = U & av20 & (fr >= 0.005) & (r((FO > 0).astype(float), 20) >= 12) & (FO > 0) & (G >= ma20) & (G >= ma60)
pe = []
for b_ in ('per_twse_early', 'per_twse'):
    pe += [pd.read_parquet(f, columns=['date', 'code', 'per', 'pbr', 'yield_pct']) for f in sorted(glob.glob(str(M.RAW / f'tsd_extra/{b_}/*/*.parquet')))]
pe = pd.concat(pe); pe['date'] = pd.to_datetime(pe['date']); pe['code'] = pe['code'].astype(str)
pe = pe.drop_duplicates(['date', 'code'], keep='last'); pe = pe[pe.code.isin(P['ci']) & pe.date.isin(P['di'])]
T, N = P['C'].shape
def pan(col):
    A = np.full((T, N), np.nan); A[pe.date.map(P['di']).values, pe.code.map(P['ci']).values] = pe[col].values; return A
PER, PBR, YLD = pan('per'), pan('pbr'), pan('yield_pct')
base = U & (PER > 0) & (PBR > 0)
def prank(X):
    o = np.full((T, N), np.nan)
    for t in range(T):
        mm = base[t] & np.isfinite(X[t])
        if mm.sum() >= 20:
            o[t, mm] = pd.Series(X[t, mm]).rank(pct=True).values
    return o
with np.errstate(invalid='ignore', divide='ignore'):
    sc = (prank(np.where(base, 1 / PER, np.nan)) + prank(np.where(base, 1 / PBR, np.nan)) + prank(np.where(base, np.nan_to_num(YLD, nan=0.0), np.nan))) / 3
    hi = pd.DataFrame(G).rolling(60).max().values; hp = np.full(G.shape, np.nan); hp[1:] = hi[:-1]; gp = np.full(G.shape, np.nan); gp[1:] = G[:-1]
    SV = base & (sc >= 0.70) & (G >= hi - 1e-12) & (gp < hp - 1e-12)
tS = int(np.where(P['IDX'] == M.START)[0][0])
out['sig_counts_mine'] = dict(F=int(SF[tS:].sum()), V=int(SV[tS:].sum())); out['sig_counts_orig'] = res['data_check']['signals_after_start']
for name, S, K_, H, st in (('F_M40', SF, fr, 40, 0.15), ('V_M40', SV, sc, 40, 0.15)):
    navm, trm = M.run(P, E50, S, K_, H, st)
    ref = nv[name].dropna()
    out[name] = dict(nav_rel_diff_max=float(((navm.reindex(ref.index) - ref) / ref).abs().max()), n_mine=len(trm), n_orig=int((tr.cell == name).sum()),
                     valid_CAGR_mine=M.stats(navm, *W['valid'])['CAGR'], valid_CAGR_orig=res['cells'][name]['valid']['CAGR'])
json.dump(out, open(HERE / 'out_m06_verdict.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:9000])
