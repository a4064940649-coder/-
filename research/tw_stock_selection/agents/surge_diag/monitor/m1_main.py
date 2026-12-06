#!/usr/bin/env python3
"""MON-33 稽核 SURGE-DIAG：監控員自己的重算程式（不 import diag.py）。一律 python3 -I -B。
只寫 surge_diag/monitor/m1_out.json。不連網、不改任何既有檔。
做法：用 longtool 公開介面與 longtool 內未改動的引擎副本 simulate_lt（研究員用的「記帳版」不用），
  逐筆成本改由交易紀錄（cost、proceeds、shares）與成本公式獨立反推；逐日成本只另加 1 行我自己的記帳並驗逐位相同。
"""
import sys, json, math, time, gc, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent.parent
sys.path.insert(0, str(AG / 'long_tool')); sys.path.insert(0, str(AG / 'long_base_v3'))
import longtool as T            # noqa
import longlib as LB            # noqa
from s75lib import s10lib, L, cslib, stlib   # noqa
import s75lib as K              # noqa

T0 = time.time(); ANN = 245
PER = {'全期': ('2008-01-01', '2026-10-31'), '訓練': ('2008-01-01', '2018-12-31'), '驗證': ('2019-01-01', '2026-10-31')}
OUT = {}


def ann(r):
    r = np.asarray(r, float)
    return float(np.exp(np.log1p(r).sum() * ANN / len(r)) - 1)


def seg(s, a, b):
    return s.loc[pd.Timestamp(a):pd.Timestamp(b)]


def cagrs(nav):
    r = nav.pct_change().iloc[1:]
    return {p: round(ann(seg(r, a, b)) * 100, 3) for p, (a, b) in PER.items()}


def mdd(nav):
    return float((nav / nav.cummax() - 1).min())


P, U = T.panel(); IDX = P.IDX
# ------------------------------------------------ 1 驗收
r = T.run(); nav = r.nav; tr = r.trades_j.copy()
base = LB.load_base('v3', 'strict')
acc = dict(same_index=bool(nav.index.equals(base.index)), n_days=len(nav),
           max_diff_cents=float((nav.round(2) - base['navC'].round(2)).abs().max()),
           max_diff_raw=float((nav - base['navC']).abs().max()), final=round(float(nav.iloc[-1]), 2))
tv3 = pd.read_csv(AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz', dtype={'code': str})
tv3 = tv3[tv3.version == 'V_BRIDGE'].reset_index(drop=True)
cols = ['sig_t', 'ent_t', 'exit_t', 'shares', 'why']
same = {c: bool((tv3[c].values == tr[c].values).all()) for c in cols}
same['code'] = bool((tv3['code'].astype(str).values == tr['code'].astype(str).values).all())
for c in ('cost', 'proceeds', 'pnl'):
    same[c + '_maxabs'] = float(np.abs(tv3[c].values - tr[c].values).max())
acc.update(n_trades=len(tr), n_v3=len(tv3), trades_cmp=same, why_counts=tr['why'].value_counts().to_dict())
r2 = T.run(cost='x2'); b2 = LB.load_base('v3', 'x2')
acc['x2_max_diff_cents'] = float((r2.nav.round(2) - b2['navC'].round(2)).abs().max()); acc['x2_final'] = round(float(r2.nav.iloc[-1]), 2)
OUT['accept'] = acc; print('accept', acc, flush=True)

# ------------------------------------------------ 2 成本口徑重跑（用 longtool 未改動的 simulate_lt；與 run() 同參數）
T._set_version('v3'); RT = T.surge_rt('B2')
S2, _, sg = T._signal(P, U, RT, 0, None); del sg


def sim(cost_key, block=None, eng=None):
    kw = dict(cost=L.COSTS[cost_key], capital=1e6, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None)
    if block is not None:
        kw['block'] = block
    return (eng or T.simulate_lt)(P, S2, U, **kw)


n0, lg0, st0 = sim('strict')
OUT['sim_equals_run'] = bool(np.array_equal(n0.values, nav.values) and np.array_equal(lg0['pnl'].values, tr['pnl'].values))
sens = {}
for ck in ('zero', 'light', 'strict', 'oddlot', 'stress05', 'strict_x2'):
    n_, _, _ = sim(ck)
    sens[ck] = dict(cagrs(n_), MDD=round(mdd(n_) * 100, 2))
    if ck == 'strict_x2':
        sens[ck]['equals_run_x2'] = bool(np.array_equal(n_.values, r2.nav.values))
OUT['sens'] = sens; print('sens', sens, flush=True)

# 研究員「記帳版」做法的獨立重做：我自己只加 1 行逐日記帳，驗證加 append 不改值（strict 與其他口徑都驗）
SRC = T._SRC; a = "        nav[t] = cash + v50 + tot\n"
assert SRC.count(a) == 1
SRCm = SRC.replace(a, a + "        _MD.append((t, st['fee'], st['tax'], st['slip'], st['e50_cost'], st['buy_val'], st['sell_val']))\n")
Gm = dict(s10lib.__dict__); exec(compile(SRCm, '<mon33>', 'exec'), Gm); sim_m = Gm['simulate_lt']
eqv = {}
for ck in ('zero', 'light', 'strict', 'oddlot', 'stress05'):
    Gm['_MD'] = []
    na, la, sa = sim(ck, eng=sim_m); nb, lb, sb = sim(ck)
    eqv[ck] = bool(np.array_equal(na.values, nb.values) and np.array_equal(la['pnl'].values, lb['pnl'].values))
    if ck == 'strict':
        MD = pd.DataFrame(Gm['_MD'], columns=['t', 'fee', 'tax', 'slip', 'e50', 'bv', 'sv'])
OUT['append_only_bitwise_equal_by_cost'] = eqv
MD['date'] = IDX[MD.t.values]; MD = MD.set_index('date')
cum = MD[['fee', 'tax', 'slip', 'e50']].sum(axis=1)
cum = pd.concat([pd.Series([0.0], index=[IDX[P.t0]]), cum])
dcost = cum.diff().iloc[1:]
nprev = nav.shift(1).reindex(dcost.index)
rS = nav.pct_change().iloc[1:]
drag = {}
for p, (a_, b_) in PER.items():
    x = seg(dcost / nprev, a_, b_); ny = len(seg(rS, a_, b_)) / ANN
    drag[p] = round(float(x.sum() / ny * 100), 3)
OUT['cost_drag_pp_per_year'] = drag
tot = st0['fee'] + st0['tax'] + st0['slip'] + st0['e50_cost']
xsl = 0.003 * (st0['buy_val'] + st0['sell_val'])
OUT['cost_comp_full_pct'] = {'fee': round(st0['fee'] / tot * 100, 2), 'tax': round(st0['tax'] / tot * 100, 2), 'xslip03': round(xsl / tot * 100, 2),
                             'halftick': round((st0['slip'] - xsl) / tot * 100, 2), 'e50': round(st0['e50_cost'] / tot * 100, 2)}
yrs_full = len(rS) / ANN
OUT['turnover_full'] = round((st0['buy_val'] + st0['sell_val']) / 2 / nav.mean() / yrs_full, 3)
# 期間周轉（用逐日 buy_val/sell_val 累計）
bvs = pd.concat([pd.Series([0.0], index=[IDX[P.t0]]), (MD['bv'] + MD['sv'])]).diff().iloc[1:]
OUT['turnover'] = {p: round(float(seg(bvs, a_, b_).sum() / 2 / seg(nav, a_, b_).mean() / (len(seg(rS, a_, b_)) / ANN)), 3) for p, (a_, b_) in PER.items()}

# ------------------------------------------------ 3 逐筆成本：由交易紀錄獨立反推
O = P.O; tick = cslib.tick; FEE, TAX, MINF = s10lib.FEE, s10lib.TAX, s10lib.MINFEE


def fee_of(sh, g):
    return stlib._fee(int(sh), g / max(int(sh), 1), FEE, MINF)


rows = []
for x in tr.itertuples():
    o_b = float(O[x.ent_t, x.j]); sh = int(x.shares)
    slb = 0.5 * float(tick(o_b)) / o_b + 0.003
    buy_cost = x.cost - sh * o_b
    b_slipx = sh * o_b * 0.003; b_tick = sh * o_b * (slb - 0.003); b_fee = buy_cost - b_slipx - b_tick
    if x.why == 'open_end':
        s_fee = s_tax = s_x = s_tick = 0.0; vopen = np.nan
    else:
        o_s = float(O[x.exit_t, x.j]); sls = 0.5 * float(tick(o_s)) / o_s + 0.003
        lo, hi = x.proceeds, x.proceeds * 1.01 + 100
        for _ in range(100):
            g = (lo + hi) / 2
            if g - fee_of(sh, g) - TAX * g > x.proceeds:
                hi = g
            else:
                lo = g
        g = (lo + hi) / 2; vopen = g / (1 - sls)
        s_fee = fee_of(sh, g); s_tax = TAX * g; s_x = vopen * 0.003; s_tick = vopen * (sls - 0.003)
    rows.append(dict(rt_cost=buy_cost + s_fee + s_tax + s_x + s_tick, fee=b_fee + s_fee, tax=s_tax, xslip=b_slipx + s_x, tick=b_tick + s_tick,
                     buy_not=sh * o_b, px=o_b))
C = pd.DataFrame(rows, index=tr.index)
tr = pd.concat([tr, C], axis=1)
tr['nav_pre'] = nav.reindex(IDX[tr.ent_t.values - 1]).values
tr['c'] = tr.pnl / tr.nav_pre
tr['ent_date'] = IDX[tr.ent_t.values]; tr['gross'] = tr.pnl + tr.rt_cost
OUT['trade_cost_recon_vs_engine'] = dict(fee=round(tr.fee.sum(), 1), tax=round(tr.tax.sum(), 1), slip=round((tr.xslip + tr.tick).sum(), 1),
                                         engine_fee=round(st0['fee'], 1), engine_tax=round(st0['tax'], 1), engine_slip=round(st0['slip'], 1))


def bucket(df):
    cat = pd.cut(df.hold_days, [0, 21, 26, 45, 70, 130, 10000], right=False, labels=['≤20', '21-25', '26-44', '45-69', '70-129', '≥130'])
    o = {}
    for lab in cat.cat.categories:
        g = df[cat == lab]
        o[lab] = dict(n=len(g), share_n=round(len(g) / len(df) * 100, 1), share_cost=round(g.rt_cost.sum() / df.rt_cost.sum() * 100, 1),
                      median_ret=round(g.ret.median() * 100, 2), win=round((g.pnl > 0).mean() * 100, 1), share_c=round(g.c.sum() / df.c.sum() * 100, 1))
    le25 = df.hold_days <= 25; ge45 = df.hold_days >= 45
    o['≤25合計'] = dict(share_n=round(le25.mean() * 100, 1), share_cost=round(df.rt_cost[le25].sum() / df.rt_cost.sum() * 100, 1),
                       share_c=round(df.c[le25].sum() / df.c.sum() * 100, 1))
    o['<45合計'] = dict(share_n=round((~ge45).mean() * 100, 1), share_c=round(df.c[~ge45].sum() / df.c.sum() * 100, 1),
                       sum_c_pct_nav=round(df.c[~ge45].sum() * 100, 2), sum_pnl=round(float(df.pnl[~ge45].sum())))
    o['≥45合計'] = dict(share_n=round(ge45.mean() * 100, 1), share_c=round(df.c[ge45].sum() / df.c.sum() * 100, 1))
    o['cost_over_gross'] = round(df.rt_cost.sum() / df.gross.sum() * 100, 1)
    return o


OUT['hold_buckets'] = {p: bucket(tr[(tr.ent_date >= a_) & (tr.ent_date <= b_)]) for p, (a_, b_) in PER.items()}

# ------------------------------------------------ 4 多空
E = pd.Series(P.E50, index=IDX); rB = E.pct_change().reindex(rS.index)
ma = E.rolling(200, min_periods=200).mean()
stMA = ((E > ma).astype(float).where(ma.notna())).shift(1).reindex(rS.index)
r12 = (E / E.shift(245) - 1).shift(1)
st12 = ((r12 > 0).astype(float).where(r12.notna())).reindex(rS.index)
reg = {}
for nm, s in (('MA200', stMA), ('12m', st12)):
    for p, (a_, b_) in PER.items():
        ss = seg(s, a_, b_); rs = seg(rS, a_, b_); rb = seg(rB, a_, b_)
        for lab, v in (('多頭', 1.0), ('空頭', 0.0)):
            m = ss == v
            x, y = rs[m], rb[m]
            reg[f'{nm}|{p}|{lab}'] = dict(share=round(m.mean() * 100, 1), surge=round(ann(x) * 100, 2), e50=round(ann(y) * 100, 2),
                                          ex=round((ann(x) - ann(y)) * 100, 2), beta=round(float(np.cov(x, y)[0, 1] / np.var(y, ddof=1)), 3))
        reg[f'{nm}|{p}|nan'] = int(ss.isna().sum())
OUT['regime'] = reg
OUT['beta_overall'] = {p: round(float(np.cov(seg(rS, a_, b_), seg(rB, a_, b_))[0, 1] / np.var(seg(rB, a_, b_), ddof=1)), 3) for p, (a_, b_) in PER.items()}
e50n = E.loc[IDX[P.t0]:]
bears = {}
for k, (a_, b_) in LB.BEARS.items():
    s1 = seg(nav, a_, b_); s2 = seg(e50n, a_, b_)
    bears[k] = dict(mdd_s=round(mdd(s1) * 100, 2), mdd_b=round(mdd(s2) * 100, 2), shallower=bool(mdd(s1) > mdd(s2)),
                    seg_s_firstlast=round((s1.iloc[-1] / s1.iloc[0] - 1) * 100, 2), seg_b_firstlast=round((s2.iloc[-1] / s2.iloc[0] - 1) * 100, 2))
pre = lambda s, a_: s.loc[:pd.Timestamp(a_)].iloc[:-1] if s.index[0] < pd.Timestamp(a_) else s.iloc[:1]
for k, (a_, b_) in LB.BEARS.items():
    s1 = nav.loc[:pd.Timestamp(b_)]; s2 = e50n.loc[:pd.Timestamp(b_)]
    p1 = nav[nav.index < pd.Timestamp(a_)]; p2 = e50n[e50n.index < pd.Timestamp(a_)]
    if len(p1):
        bears[k]['seg_s_prevclose'] = round((s1.iloc[-1] / p1.iloc[-1] - 1) * 100, 2); bears[k]['seg_b_prevclose'] = round((s2.iloc[-1] / p2.iloc[-1] - 1) * 100, 2)
OUT['bears'] = bears
dly = r.daily
OUT['stockfrac_mean'] = {p: round(float(seg(dly.stockfrac, a_, b_).mean()) * 100, 1) for p, (a_, b_) in PER.items()}
sat_idle = 1 - dly.stockfrac / (1 - dly.B / dly.navC)
OUT['sat_idle_mean'] = {p: round(float(seg(sat_idle, a_, b_).mean()) * 100, 1) for p, (a_, b_) in PER.items()}
OUT['npos_mean'] = {p: round(float(seg(dly.npos, a_, b_).mean()), 2) for p, (a_, b_) in PER.items()}
# 時點：買進 O[ent]/C_raw[ent-1]-1 與 O/REF-1
bt, bj = tr.ent_t.values, tr.j.values
g1 = P.O[bt, bj] / P.C[bt - 1, bj] - 1; g2 = P.O[bt, bj] / P.REF[bt, bj] - 1
OUT['entry_gap'] = dict(mean_vs_rawclose=round(float(np.nanmean(g1)) * 100, 3), median=round(float(np.nanmedian(g1)) * 100, 3),
                        mean_vs_ref=round(float(np.nanmean(g2)) * 100, 3))

# ------------------------------------------------ 5 集中度＋禁買前 N 大（引擎實跑）
conc = {}
ban_runs = {}
for p, (a_, b_) in PER.items():
    df = tr[(tr.ent_date >= a_) & (tr.ent_date <= b_)]
    dc = df.sort_values('c', ascending=False); totc = dc.c.sum(); n = len(df)
    k5 = int(round(n * 0.05))
    o = dict(n=n, win=round((df.pnl > 0).mean() * 100, 1), top10=round(dc.c.iloc[:10].sum() / totc * 100, 1), top20=round(dc.c.iloc[:20].sum() / totc * 100, 1),
             top5pct=round(dc.c.iloc[:k5].sum() / totc * 100, 1), k5=k5,
             pf=round(df.pnl[df.pnl > 0].sum() / -df.pnl[df.pnl <= 0].sum(), 2))
    # 近似（研究員公式，自己寫）
    rp = nav.pct_change().iloc[1:]; base_cagr = ann(seg(rp, a_, b_)); nd = len(seg(rp, a_, b_))
    G = float(np.prod(1 + seg(rp, a_, b_).values))
    for kk in (10, 20):
        top = dc.iloc[:kk]
        r50 = P.E50O[np.minimum(top.exit_t.values, P.T - 1)] / P.E50O[top.ent_t.values] - 1
        f50 = float(np.prod((1 + top.buy_not.values / top.nav_pre.values * r50) / (1 + top.c.values)))
        fc = float(np.prod(1 / (1 + top.c.values)))
        o[f'approx_ex{kk}_0050'] = round(((G * f50) ** (ANN / nd) - 1) * 100, 2); o[f'approx_ex{kk}_cash'] = round(((G * fc) ** (ANN / nd) - 1) * 100, 2)
        # 引擎實跑：A＝只在原進場日禁買那一檔（引擎 block，名單其他股依序遞補，剩下空位照常掃 0050）
        #           B＝在原持有期間 [進場, 出場] 全程禁買那一檔（防止下個月又買回同一段漲幅）
        for var in ('A', 'B'):
            blk = {}
            for x in top.itertuples():
                blk.setdefault(int(x.j), []).append((int(x.ent_t), int(x.ent_t) if var == 'A' else int(x.exit_t)))
            nb_, lb_, sb_ = sim('strict', block=blk)
            rb_ = nb_.pct_change().iloc[1:]
            res = dict(CAGR=round(ann(seg(rb_, a_, b_)) * 100, 2), CAGR_full=round(ann(rb_) * 100, 2), MDD_full=round(mdd(nb_) * 100, 2),
                       n_trades=len(lb_), blk_dropped=int(sb_['blk_dropped']),
                       banned_reentered=int(sum(((lb_.j == x.j) & (lb_.ent_t > x.ent_t) & (lb_.ent_t <= x.exit_t)).any() for x in top.itertuples())))
            # 遞補：被禁那天同一執行日新買進的股票
            new = lb_.merge(tr[['j', 'ent_t']], on=['j', 'ent_t'], how='left', indicator=True)
            res['new_trades_not_in_base'] = int((new['_merge'] == 'left_only').sum())
            ban_runs[f'{p}|ex{kk}|{var}'] = res
            del nb_, lb_, sb_; gc.collect()
    o['top10_list'] = [dict(code=str(x.code), ent=str(x.ent_date.date()), c=round(x.c * 100, 2), ret=round(x.ret * 100, 1)) for x in dc.iloc[:10].itertuples()]
    conc[p] = o
OUT['conc'] = conc; OUT['ban_runs'] = ban_runs
print('conc', json.dumps(conc, ensure_ascii=False)[:2000], flush=True); print('ban', ban_runs, flush=True)

# ------------------------------------------------ 6 20 條路徑
paths = {}
for s in K.SHIFTS:
    for cap in K.CAPS:
        rr = T.run(shift=s, capital=cap)
        paths[f'{int(cap / 1e4)}|{s}'] = dict(cagrs(rr.nav), MDD=round(mdd(rr.nav) * 100, 2))
        del rr; gc.collect()
pdf = pd.DataFrame(paths).T
OUT['paths20'] = dict(median={c: round(float(pdf[c].median()), 2) for c in pdf.columns}, min={c: round(float(pdf[c].min()), 2) for c in pdf.columns},
                      max={c: round(float(pdf[c].max()), 2) for c in pdf.columns},
                      by_shift_valid_median={s: round(float(pdf.loc[[i for i in pdf.index if i.endswith(f'|{s}')], '驗證'].median()), 2) for s in K.SHIFTS},
                      by_cap_full_median={c: round(float(pdf.loc[[i for i in pdf.index if i.startswith(f'{int(c / 1e4)}|')], '全期'].median()), 2) for c in K.CAPS},
                      main_valid_rank=int((pdf['驗證'] >= pdf.loc['100|0', '驗證']).sum()))
OUT['scorecard'] = dict(surge=cagrs(nav), e50=cagrs(e50n), MDD=round(mdd(nav) * 100, 2), MDD_e50=round(mdd(e50n) * 100, 2))
OUT['meta'] = dict(runtime_s=round(time.time() - T0, 1), engine_sha=T.SRC_SHA['simulate_lt'],
                   maxrss_mb=T.rss_mb(), generated_utc=time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()))
(HERE / 'm1_out.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
print('done', OUT['meta'], flush=True)
