#!/usr/bin/env python3
"""S156 步驟 2 主計算（SPEC 第二～六節；上市）。python3 -I -B s1_main.py → monthly_B2.csv、monthly_MASK.csv、results_main.json"""
import sys, json, hashlib, time, resource
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from scipy.stats import rankdata
import s156lib as X
from s156lib import K, cslib, nw_t, t_iid, welch
HERE = X.HERE; T0 = time.time()
assert hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest() in (HERE / 'SPEC.sha256').read_text(), 'SPEC 被改過'
P, U = X.load()
G = P.G; E50 = P.E50; COLS = np.array(P.COLS).astype(str)
cov = json.load(open(HERE / 'coverage.json'))
# 現存公司（口徑 B）：重算，同 s0_coverage 的定義
import glob
z = np.load(X.EXT / 'panel_cs.npz'); idx0 = pd.DatetimeIndex(z['IDX']); last = {}
ok_ = (z['MK'] > 0) & np.isfinite(z['C'])                      # 陣列只解壓一次（第一版在迴圈內反覆解壓，跑了 20 分鐘；結果相同）
for j, c in enumerate(z['COLS'].astype(str)):
    w = np.flatnonzero(ok_[:, j])
    if len(w): last[c] = idx0[w[-1]]
zo = np.load('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/eng/cache/panel_cs.npz'); oi = pd.DatetimeIndex(zo['IDX']); keep = oi <= idx0[-1]
ok_ = (zo['MK'] > 0) & np.isfinite(zo['C']) & keep[:, None]
for j, c in enumerate(zo['COLS'].astype(str)):
    w = np.flatnonzero(ok_[:, j])
    if len(w): last[c] = max(last.get(c, oi[w[-1]]), oi[w[-1]])
del z, zo, ok_
ALIVE = np.array([last.get(c, pd.Timestamp('1900-01-01')) >= pd.Timestamp('2026-10-01') for c in COLS])
assert len(last) and (~ALIVE).sum() > 100


def spear(a, b):
    if len(a) < 10: return np.nan
    ra, rb = rankdata(a), rankdata(b)
    return float(np.corrcoef(ra, rb)[0, 1])


def q51(s, r):
    lo, hi = np.quantile(s, 0.2), np.quantile(s, 0.8)
    return float(r[s >= hi].mean() - r[s <= lo].mean())


def month_table(rule):
    F = X.surge(P, rule); Z = F['S']['STD']; av = F['av']
    RT = dict(S=Z, av=av); sg = K.signal(P, U, RT, 0)
    eng = {x['k']: sorted(x['targets']) for x in sg['info']}
    ms = [m for m in Z.index if 61 <= av[m] < P.T and int((U[av[m]] & np.isfinite(Z.loc[m].to_numpy())).sum()) >= 50]
    rows = []; mism = 0
    for m in ms:
        k = av[m]; k2 = av.get(m + 1, P.T)
        s = cslib.ins15_mask_row(P, m, k, Z.loc[m].to_numpy())
        fin = U[k] & np.isfinite(s)
        # L 名單（與是否有完整持有期無關，先做驗收）
        o = np.flatnonzero(fin)[np.argsort(-s[fin], kind='stable')]
        okm = fin & P.F_MA60[k]; om = np.flatnonzero(okm)[np.argsort(-s[okm], kind='stable')]
        L1 = o[:10]; L2 = om[:10]; L3 = L2[P.RET20[k][L2] > 0.10]; L2b = L1[P.RET20[k][L1] > 0.10]; L5 = om[10:50]
        if k in eng: mism += int(sorted(COLS[L3]) != eng[k])
        else: mism += int(len(L3) > 0)
        if k2 >= P.T: continue
        r = G[k2] / G[k] - 1; e50 = float(E50[k2] / E50[k] - 1)
        row = dict(month=str(m), sig_date=str(P.IDX[k].date()), year=int(P.IDX[k].year), k=int(k), k2=int(k2), e50=e50)
        for tag, msk in (('A', fin), ('B', fin & ALIVE)):
            ss, rr = s[msk], r[msk]; ew = float(rr.mean()); sd = float(rr.std(ddof=1))
            f1 = q51(ss, rr); top = rr[ss >= np.quantile(ss, 0.9)]
            row.update({f'n_{tag}': int(msk.sum()), f'ew_{tag}': ew, f'sd_{tag}': sd, f'F1_{tag}': f1, f'F2_{tag}': spear(ss, rr), f'F3_{tag}': float(top.mean() - ew), f'F4_{tag}': f1 / sd,
                        f'tail30_{tag}': float((rr >= 0.30).mean())})
        # 規模三層（口徑 A；60 日均成交值）
        v = P.V60[k][fin]; ss, rr = s[fin], r[fin]; c1, c2 = np.quantile(v, [1 / 3, 2 / 3])
        for nm, mk in (('F5_big', v > c2), ('F6_mid', (v > c1) & (v <= c2)), ('F7_small', v <= c1)):
            row[nm] = q51(ss[mk], rr[mk])
        ewA = row['ew_A']; q5 = fin & (np.nan_to_num(s, nan=-np.inf) >= np.quantile(s[fin], 0.8))
        for nm, L in (('LQ5', np.flatnonzero(q5)), ('L1', L1), ('L2', L2), ('L3', L3), ('L2b', L2b), ('L5', L5)):
            row[f'n_{nm}'] = int(len(L)); row[nm] = float(r[L].mean()) if len(L) else np.nan
        row['L2_tail30'] = float((r[L2] >= 0.30).mean()) if len(L2) else np.nan
        row['L2_alive_n'] = int(ALIVE[L2].sum())
        # 口徑 B 的 L2（成對比較用）
        okb = okm & ALIVE; ob = np.flatnonzero(okb)[np.argsort(-s[okb], kind='stable')][:10]
        row['L2_B'] = float(r[ob].mean()) if len(ob) else np.nan
        # 時間剖面（口徑 A 的 Q5−Q1）
        ss = s[fin]; lo, hi = np.quantile(ss, 0.2), np.quantile(ss, 0.8); jq5 = np.flatnonzero(fin)[ss >= hi]; jq1 = np.flatnonzero(fin)[ss <= lo]
        seg = lambda a, b: float((G[b, jq5] / G[a, jq5] - 1).mean() - (G[b, jq1] / G[a, jq1] - 1).mean())
        k5 = min(k + 5, k2)
        row.update(T1=seg(k - 10, k), T2=seg(k, k5), T3=seg(k5, k2) if k2 > k5 else 0.0, hold_days=int(k2 - k))
        rows.append(row)
    d = pd.DataFrame(rows)
    return d, dict(n_months_valid=len(ms), n_months_with_return=len(d), L3_vs_engine_mismatch_months=mism, engine_signal_months=len(eng))


SEG = {'X0 2006-02～2007-12': ('2006-01-01', '2007-12-31'), 'X1 2008～2012': ('2008-01-01', '2012-12-31'), 'X2 2013～2018': ('2013-01-01', '2018-12-31'), 'X3 2019～2026': ('2019-01-01', '2026-12-31'),
       'PRE 2006-02～2018': ('2006-01-01', '2018-12-31'), "PRE′ 2008～2018": ('2008-01-01', '2018-12-31'), 'LATE 2019～2026': ('2019-01-01', '2026-12-31'),
       'OOS 2008-01～2015-06': ('2008-01-01', '2015-06-30'), 'IS 2015-07 起': ('2015-07-01', '2026-12-31'), 'IS前 2015-07～2018-12': ('2015-07-01', '2018-12-31'),
       'X3 扣 2020～2021': None, '全期': ('2006-01-01', '2026-12-31')}


def sel(d, name):
    dt = pd.to_datetime(d['sig_date'])
    if name == 'X3 扣 2020～2021':
        return (dt >= '2019-01-01') & ~dt.dt.year.isin([2020, 2021])
    a, b = SEG[name]; return (dt >= a) & (dt <= b)


def st(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    if len(x) == 0: return dict(n=0)
    return dict(n=int(len(x)), mean_pct=float(x.mean() * 100), t=t_iid(x), t_nw6=nw_t(x), pos=float((x > 0).mean()))


def series(d):
    S = {}
    for c in ('F1_A', 'F1_B', 'F2_A', 'F2_B', 'F3_A', 'F3_B', 'F4_A', 'F4_B', 'F5_big', 'F6_mid', 'F7_small', 'T1', 'T2', 'T3', 'sd_A', 'sd_B', 'tail30_A', 'tail30_B', 'L2_tail30', 'ew_A', 'e50'):
        S[c] = d[c]
    for nm in ('LQ5', 'L1', 'L2', 'L3', 'L2b', 'L5'):
        S[f'{nm}_vsEW'] = d[nm] - d['ew_A']; S[f'{nm}_vs0050'] = d[nm] - d['e50']
    S['inc_top10 (L1−LQ5)'] = d['L1'] - d['LQ5']; S['inc_ma60 (L2−L1)'] = d['L2'] - d['L1']; S['inc_mom (L3−L2)'] = d['L3'] - d['L2']; S['inc_rule (L3−LQ5)'] = d['L3'] - d['LQ5']
    S['inc_mom_alt (L2b−L1)'] = d['L2b'] - d['L1']
    S['d_F1 (B−A)'] = d['F1_B'] - d['F1_A']; S['d_L2 (B−A)'] = d['L2_B'] - d['L2']; S['L2B_vsEWB'] = d['L2_B'] - d['ew_B']
    return S


out = {}
for rule in ('B2', 'MASK'):
    d, chk = month_table(rule); d.to_csv(HERE / f'monthly_{rule}.csv', index=False)
    S = series(d); res = dict(check=chk, by_segment={}, by_year={})
    for nm, x in S.items():
        res['by_segment'][nm] = {sg: st(x[sel(d, sg)]) for sg in SEG}
        res['by_year'][nm] = {int(y): (float(np.nanmean(x[d['year'] == y]) * 100) if np.isfinite(x[d['year'] == y]).any() else None) for y in sorted(d['year'].unique())}
    res['counts_by_segment'] = {sg: {c: float(d.loc[sel(d, sg), c].mean()) for c in ('n_A', 'n_B', 'n_L1', 'n_L2', 'n_L3', 'n_L2b', 'n_L5', 'L2_alive_n', 'hold_days')} | dict(months=int(sel(d, sg).sum()), months_L3_empty=int((d.loc[sel(d, sg), 'n_L3'] == 0).sum())) for sg in SEG}
    W = {}
    pairs = dict(LATE_vs_PRE=('LATE 2019～2026', 'PRE 2006-02～2018'), LATE_vs_PRE2=('LATE 2019～2026', "PRE′ 2008～2018"), IS_vs_OOS=('IS 2015-07 起', 'OOS 2008-01～2015-06'),
                 X3_vs_X2=('X3 2019～2026', 'X2 2013～2018'), X2_vs_X1=('X2 2013～2018', 'X1 2008～2012'), ISpre_vs_OOS=('IS前 2015-07～2018-12', 'OOS 2008-01～2015-06'))
    for nm, x in S.items():
        W[nm] = {pk: dict(diff_pct=float((np.nanmean(x[sel(d, a)]) - np.nanmean(x[sel(d, b)])) * 100), welch_t=welch(x[sel(d, a)], x[sel(d, b)])) for pk, (a, b) in pairs.items()}
    res['welch'] = W
    # (d) 成對檢查：2006-02～2010-12
    m5 = (pd.to_datetime(d['sig_date']) <= '2010-12-31')
    res['d_check_2006_2010'] = {nm: st(S[nm][m5]) for nm in ('d_F1 (B−A)', 'd_L2 (B−A)')}
    res['d_check_2006_2010']['F1_A'] = st(S['F1_A'][m5]); res['d_check_2006_2010']['F1_B'] = st(S['F1_B'][m5]); res['d_check_2006_2010']['L2_vsEW'] = st(S['L2_vsEW'][m5]); res['d_check_2006_2010']['L2B_vsEWB'] = st(S['L2B_vsEWB'][m5])
    # 比值類（S3、S4）
    rat = {}
    for c in ('sd_A', 'sd_B', 'tail30_A', 'tail30_B', 'L2_tail30'):
        for pk, (a, b) in (('LATE_vs_PRE', pairs['LATE_vs_PRE']), ('LATE_vs_PRE2', pairs['LATE_vs_PRE2'])):
            xa, xb = S[c][sel(d, a)], S[c][sel(d, b)]
            rat[f'{c}|{pk}'] = dict(late=float(np.nanmean(xa)), pre=float(np.nanmean(xb)), ratio=float(np.nanmean(xa) / np.nanmean(xb)), welch_t=welch(xa, xb))
    res['ratios'] = rat
    # T1 占比
    res['timing_share'] = {sg: (lambda a, b, c: dict(T1=a * 100, T2=b * 100, T3=c * 100, T1_share=a / (a + b + c) if (a + b + c) != 0 else None))(*[float(np.nanmean(S[t][sel(d, sg)])) for t in ('T1', 'T2', 'T3')]) for sg in SEG}
    out[rule] = res
    if rule == 'B2': DB2 = d

# ---------------------------------------------------------------- S158 滾動指標（口徑 A、B2）
d = DB2; f1 = d['F1_A'].to_numpy(); ic = d['F2_A'].to_numpy(); mon = d['month'].to_numpy()
roll = []
for i in range(35, len(d)):
    w1, w2 = f1[i - 35:i + 1], ic[i - 35:i + 1]
    roll.append(dict(end_month=mon[i], M1=t_iid(w1), M2=float(w2.mean()), M3=float((w1 > 0).mean())))
RL = pd.DataFrame(roll); RL.to_csv(HERE / 'monitor_history.csv', index=False)
mon_out = {}
for c, red in (('M1', 0.0), ('M2', 0.0), ('M3', 0.5)):
    p10 = float(np.percentile(RL[c], 10)); i = int(RL[c].idxmin())
    mon_out[c] = dict(red=red, p10=p10, yellow=(p10 if p10 > red else None), hist_min=float(RL[c].min()), hist_min_end=str(RL.loc[i, 'end_month']), hist_median=float(RL[c].median()), last=float(RL[c].iloc[-1]), last_end=str(RL['end_month'].iloc[-1]),
                      n_windows=int(len(RL)), n_at_or_below_red=int((RL[c] <= red).sum()), red_windows=[str(RL['end_month'][RL[c] <= red].min()), str(RL['end_month'][RL[c] <= red].max())] if (RL[c] <= red).any() else None,
                      first_end=str(RL['end_month'].iloc[0]))
out['S158'] = mon_out

# ---------------------------------------------------------------- 市場結構（逐年）
has = P.has & (P.MK == 1); yr = P.IDX.year
amt = np.where(has, np.nan_to_num(P.AMT), 0.0).sum(1)
with np.errstate(invalid='ignore'):
    lu = (has & (P.C >= P.LIMUP - 1e-9)).sum(1) / has.sum(1); ld = (has & (P.C <= P.LIMDN + 1e-9)).sum(1) / has.sum(1)
ms = {}
for y in range(2005, 2027):
    m = yr == y
    ms[y] = dict(days=int(m.sum()), avg_daily_value_bn=float(amt[m].mean() / 1e9), n_traded=float(has[m].sum(1).mean()), limit_up_pct=float(lu[m].mean() * 100), limit_down_pct=float(ld[m].mean() * 100))
for y, g in DB2.groupby('year'):
    ms[int(y)].update(xs_sd_pct=float(g['sd_A'].mean() * 100), tail30_univ_pct=float(g['tail30_A'].mean() * 100), tail30_L2_pct=float(g['L2_tail30'].mean() * 100), n_univ_surge=float(g['n_A'].mean()))
try:
    dt = pd.read_csv('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/scr_extra/daytrade_5y.csv.gz', dtype={'code': str}, parse_dates=['date'])
    dt = dt[dt['code'].isin(set(COLS))]
    for y, g in dt.groupby(dt['date'].dt.year):
        ms[int(y)].update(daytrade_ratio_mean_pct=float(g['dt_ratio'].mean()), daytrade_ratio_median_pct=float(g['dt_ratio'].median()), daytrade_first=str(g['date'].min().date()))
except Exception as e:
    ms['daytrade_error'] = repr(e)
out['market_structure'] = ms

# ---------------------------------------------------------------- 帳戶層：樣本內外、集中度
nav = pd.read_csv(X.V3 / 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
def mret(s):
    g = s.groupby([s.index.year, s.index.month]); v = g.last(); v.index = pd.PeriodIndex([f'{a}-{b:02d}' for a, b in v.index], freq='M'); return v.pct_change().dropna()
def acct(s, b, a_, b_):
    ex = (mret(s) - mret(b)); ex = ex[(ex.index >= pd.Period(a_, 'M')) & (ex.index <= pd.Period(b_, 'M'))].to_numpy()
    return dict(months=int(len(ex)), ex_ann_pp=float(ex.mean() * 1200), t=t_iid(ex), t_nw6=nw_t(ex))
AW = {'OOS 2008-02～2015-06': ('2008-02', '2015-06'), 'IS 2015-07～2026-10': ('2015-07', '2026-10'), 'IS前 2015-07～2018-12': ('2015-07', '2018-12'), '2019-01～2026-10': ('2019-01', '2026-10'),
      '2008-02～2012-12': ('2008-02', '2012-12'), '2013-01～2018-12': ('2013-01', '2018-12'), '全期 2008-02～2026-10': ('2008-02', '2026-10')}
ac = {v: {w: acct(nav[v], nav['0050'], *ab) for w, ab in AW.items()} for v in ('V_BRIDGE', 'V_MASK')}
ne = pd.read_csv(X.AG / 's154_long_horizon' / 'nav_ext_2006_2026.csv.gz', parse_dates=['date']).set_index('date')
out['ext_nav_columns'] = list(ne.columns)
ec = [c for c in ne.columns if c not in ('0050',)][0]; eb = '0050' if '0050' in ne.columns else ne.columns[-1]
ac['EXT'] = {'EXT 2006-02～2007-12': acct(ne[ec], ne[eb], '2006-02', '2007-12'), 'cols': [ec, eb]}
exm = mret(nav['V_BRIDGE']) - mret(nav['0050'])
a_is = exm[exm.index >= pd.Period('2015-07', 'M')].to_numpy(); a_oos = exm[exm.index <= pd.Period('2015-06', 'M')].to_numpy()
ac['welch_IS_vs_OOS_V_BRIDGE'] = welch(a_is, a_oos)
x3 = exm[exm.index >= pd.Period('2019-01', 'M')]; x3x = x3[~x3.index.year.isin([2020, 2021])]
rs = mret(nav['V_BRIDGE']); rb = mret(nav['0050']); keepm = (rs.index >= pd.Period('2019-01', 'M')) & ~rs.index.year.isin([2020, 2021])
ann = lambda r: float((1 + r).prod() ** (12 / len(r)) - 1)
ac['C2_ex_2020_2021'] = dict(months=int(len(x3x)), ex_ann_pp=float(x3x.mean() * 1200), t=t_iid(x3x.to_numpy()), t_nw6=nw_t(x3x.to_numpy()), strat_ann=ann(rs[keepm]), e0050_ann=ann(rb[keepm]),
                             full_2019=dict(months=int(len(x3)), ex_ann_pp=float(x3.mean() * 1200), t=t_iid(x3.to_numpy()), strat_ann=ann(rs[rs.index >= pd.Period('2019-01', 'M')]), e0050_ann=ann(rb[rb.index >= pd.Period('2019-01', 'M')])))
tr = pd.read_csv(X.V3 / 'trades_v3.csv.gz', dtype={'code': str}, parse_dates=['sig_date', 'ent_date', 'exit_date']); tr = tr[tr['version'] == 'V_BRIDGE'].reset_index(drop=True)
ci = {c: j for j, c in enumerate(COLS)}; di = {dd: i for i, dd in enumerate(P.IDX)}
def conc(t):
    p = t['pnl'].sort_values(ascending=False); tot = float(p.sum())
    return dict(n=int(len(t)), pnl_total=tot, top5_share=float(p.iloc[:5].sum() / tot) if tot else None, top10_share=float(p.iloc[:10].sum() / tot) if tot else None, n_ret_ge_100pct=int((t['ret'] >= 1.0).sum()), n_ret_ge_50pct=int((t['ret'] >= 0.5).sum()),
                mean_ret=float(t['ret'].mean()), median_ret=float(t['ret'].median()), win=float((t['ret'] > 0).mean()))
ac['C3_concentration'] = {sg: conc(tr[(tr['ent_date'] >= a) & (tr['ent_date'] <= b)]) for sg, (a, b) in (('X1 2008～2012', ('2008-01-01', '2012-12-31')), ('X2 2013～2018', ('2013-01-01', '2018-12-31')), ('X3 2019～2026', ('2019-01-01', '2026-12-31')))}
t3 = tr[tr['ent_date'] >= '2019-01-01'].sort_values('pnl', ascending=False)
navb = nav['V_BRIDGE']; r0 = navb.pct_change().fillna(0.0); prev = navb.shift(1)
def drop_trades(tt):
    adj = pd.Series(0.0, index=navb.index)
    for _, q in tt.iterrows():
        e, x_, j = di[q['ent_date']], di[q['exit_date']], ci[q['code']]
        V = np.empty(x_ - e + 2); V[0] = q['cost']; V[1] = q['cost'] * P.C[e, j] / P.O[e, j] if np.isfinite(P.O[e, j]) and P.O[e, j] > 0 else q['cost']
        for i, t_ in enumerate(range(e + 1, x_ + 1)): V[i + 2] = V[1] * G[t_, j] / G[e, j]
        V[-1] = q['proceeds'] if x_ > e else q['proceeds']
        if x_ == e: V = np.array([q['cost'], q['proceeds']])
        W = q['cost'] * E50[e - 1:x_ + 1] / E50[e - 1]
        dd_ = np.diff(V) - np.diff(W)
        adj.loc[P.IDX[e:x_ + 1]] += pd.Series(dd_, index=P.IDX[e:x_ + 1]).reindex(adj.loc[P.IDX[e:x_ + 1]].index).to_numpy()
    r1 = r0 - adj / prev.fillna(navb.iloc[0]); n1 = (1 + r1).cumprod() * navb.iloc[0]
    s = n1.loc['2018-12-28':]; b = nav['0050'].loc['2018-12-28':]
    cg = lambda v: float((v.iloc[-1] / v.iloc[0]) ** (365.25 / (v.index[-1] - v.index[0]).days) - 1)
    ex = (mret(n1) - mret(nav['0050'])); ex = ex[ex.index >= pd.Period('2019-01', 'M')].to_numpy()
    return dict(cagr=cg(s), cagr_0050=cg(b), ex_ann_pp=float(ex.mean() * 1200), t=t_iid(ex), t_nw6=nw_t(ex), removed=[dict(code=q['code'], ent=str(q['ent_date'].date()), exit=str(q['exit_date'].date()), ret=float(q['ret']), pnl=float(q['pnl'])) for _, q in tt.iterrows()])
ac['C1_drop_top'] = dict(base=drop_trades(t3.iloc[:0]), top5=drop_trades(t3.iloc[:5]), top10=drop_trades(t3.iloc[:10]), n_trades_2019=int(len(t3)))
out['account'] = ac
out['meta'] = dict(spec_sha256=hashlib.sha256((HERE / 'SPEC.txt').read_bytes()).hexdigest(), n_alive=int(ALIVE.sum()), n_cols=int(len(COLS)), runtime_s=round(time.time() - T0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
(HERE / 'results_main.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
print(json.dumps(dict(check={r: out[r]['check'] for r in ('B2', 'MASK')}, meta=out['meta'], S158=out['S158']), ensure_ascii=False, indent=1))
