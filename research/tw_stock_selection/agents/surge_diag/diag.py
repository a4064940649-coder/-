#!/usr/bin/env python3
"""SURGE-DIAG：主策略 SURGE W10_70 弱點體檢（描述性診斷；不測新規則、不改 SURGE、試驗數 +0）。一律 python3 -I -B。
只寫本資料夾的 results.json（run_log.txt 由呼叫者用 tee 寫）。不連網、不改任何既有檔、不用 TAIFEX。

資料：long_base_v3（主帳戶逐日淨值）、long_tool.longtool（公開介面重跑基底取得逐筆交易；先驗收逐日差 0，否則停）、
      0050 含息序列（面板 P.E50＝s75 v2 e50_spliced.csv，2007 起可暖機）、產業別（tw-stock-screener stock_list.csv 現行分類往回套＋代碼前兩碼回推）。
逐筆成本：在記憶體裡複製 longtool 已替換的引擎原始碼，再加 6 處「只記帳、不改值」的 append（每處先檢查只出現一次），
          跑出來的淨值必須與 longtool.run() 逐位相同（驗收 A3），才使用它的逐筆成本紀錄。
年化：一律 245 日口徑 Π(1+r)^(245/n)−1。
"""
import sys, json, math, time, hashlib, resource, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 'long_tool'))
sys.path.insert(0, str(AG / 'long_base_v3'))
import longtool as T          # noqa: E402
import longlib as LB          # noqa: E402
from s75lib import s10lib, L  # noqa: E402

T0 = time.time()
ANN = 245
TRAIN = ('2008-01-01', '2018-12-31'); VALID = ('2019-01-01', '2026-10-31')
PERIODS = {'全期': ('2008-01-01', '2026-10-31'), '訓練_2008-2018': TRAIN, '驗證_2019-2026': VALID}
EXPECT_FINAL = 52939143.42
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
OUT = {}


def log(*a):
    print(*a, flush=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def ann(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    if len(r) == 0:
        return float('nan')
    return float(np.exp(np.log1p(r).sum() * ANN / len(r)) - 1)


def mdd_of_returns(r):
    w = np.cumprod(1 + np.asarray(r, float)); w = np.concatenate([[1.0], w])
    return float((w / np.maximum.accumulate(w) - 1).min())


def sl(s, a, b):
    return s.loc[pd.Timestamp(a):pd.Timestamp(b)]


def r4(x, n=4):
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), n)
    return x


# ================================================================ 0. 重跑基底＋驗收
log('== SURGE-DIAG 開始', time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime()))
P, U = T.panel()
base = LB.load_base('v3', 'strict')
r = T.run()
nav = r.nav
d_c = (nav.round(2) - base['navC'].round(2)).abs()
acc = dict(n_days=int(len(nav)), n_days_base=int(len(base)), same_index=bool(nav.index.equals(base.index)),
           max_abs_diff_cents=float(d_c.max()), n_days_diff=int((d_c > 0).sum()), final_nav=round(float(nav.iloc[-1]), 2), expect_final=EXPECT_FINAL)
tv3 = pd.read_csv(AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7/trades_v3.csv.gz')
tv3 = tv3[tv3['version'] == 'V_BRIDGE'].reset_index(drop=True)
tr = r.trades_j.copy()
same_tr = (len(tv3) == len(tr) and (tv3['code'].astype(str).values == tr['code'].astype(str).values).all()
           and (tv3['ent_t'].values == tr['ent_t'].values).all() and (tv3['exit_t'].values == tr['exit_t'].values).all()
           and np.allclose(tv3['pnl'].values, tr['pnl'].values, rtol=0, atol=1e-6))
acc.update(n_trades=int(len(tr)), n_trades_published=int(len(tv3)), trades_same_as_published=bool(same_tr))
acc['pass'] = bool(acc['same_index'] and acc['max_abs_diff_cents'] == 0 and acc['final_nav'] == EXPECT_FINAL and same_tr)
log('驗收 A1 重跑基底對 long_base_v3：', acc)
if not acc['pass']:
    OUT['acceptance'] = acc
    (HERE / 'results.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1))
    sys.exit('驗收失敗：重跑基底與 long_base_v3 不是逐日差 0，依指示停止')

# x2 也核對（成本×2 的影響要用）
r2 = T.run(cost='x2')
b2 = LB.load_base('v3', 'x2')
acc['x2_max_abs_diff_cents'] = float((r2.nav.round(2) - b2['navC'].round(2)).abs().max())
log('驗收 A2 成本×2 對 base_daily_v3_x2 最大差（分）：', acc['x2_max_abs_diff_cents'])

# ================================================================ 1. 記帳版引擎（只加 append，不改任何值）
ADD = [
    ("st['buy_val'] += sh * o; st['fee'] += f; st['slip'] += sh * o * sl + oc; st['n_buy'] += 1",
     "; _ORD.append((t, int(j), 'B', sh * o, f, 0.0, sh * o * sl + oc, sh * o * xs, sh, o))"),
    ("st['sell_val'] += vopen * frac; st['fee'] += f; st['tax'] += tx; st['slip'] += vopen * frac * sl",
     "; _ORD.append((t, int(j), 'S', vopen * frac, f, tx, vopen * frac * sl, vopen * frac * xs, sh, o))"),
    ("st['sell_val'] += vo * frac; st['fee'] += f; st['tax'] += tx; st['slip'] += vo * frac * sl",
     "; _ORD.append((t, int(k), 'T', vo * frac, f, tx, vo * frac * sl, vo * frac * xs, sh, o))"),
    ("v50 -= x; cash += net; st['e50_cost'] += x - net; st['e50_orders'] += 1",
     "; _E50.append((t, -1, x, x - net))"),
    ("st['e50_cost'] += cash - val; st['e50_orders'] += 1",
     "; _E50.append((t, 1, cash, cash - val))"),
]
SRC2 = T._SRC
for a, b in ADD:
    assert SRC2.count(a) == 1, f'記帳插入點不唯一：{a[:50]}'
    SRC2 = SRC2.replace(a, a + b)
a = "        nav[t] = cash + v50 + tot\n"
assert SRC2.count(a) == 1
SRC2 = SRC2.replace(a, a + "        _DAY.append((t, st['fee'], st['tax'], st['slip'], st['e50_cost'], cash, v50, B))\n")
G2 = dict(s10lib.__dict__)
exec(compile(SRC2, '<surge_diag simulate_lt+log>', 'exec'), G2)
sim_log = G2['simulate_lt']


def run_logged(cost_key='strict', shift=0, capital=1e6):
    T._set_version('v3')
    RT = T.surge_rt('B2')
    S2, _, sg = T._signal(P, U, RT, shift, None)
    G2['_ORD'] = []; G2['_DAY'] = []; G2['_E50'] = []
    kw = dict(cost=L.COSTS[cost_key], capital=capital, cap_pct=0.05, sat_w=0.7, sizing='W10', lock=False, band=0.10, slots=10, ndiv=None, idle='e50', H=None)
    n, lg, st = sim_log(P, S2, U, **kw)
    ordr = pd.DataFrame(G2['_ORD'], columns=['t', 'j', 'side', 'notional', 'fee', 'tax', 'slip', 'slip_x', 'sh', 'px'])
    day = pd.DataFrame(G2['_DAY'], columns=['t', 'fee', 'tax', 'slip', 'e50c', 'cash', 'v50', 'B'])
    e50 = pd.DataFrame(G2['_E50'], columns=['t', 'dir', 'notional', 'cost'])
    del sg
    return n, lg, st, ordr, day, e50


navL, lgL, stL, ORD, DAY, E50L = run_logged('strict')
acc['logged_engine_bitwise_equal'] = bool(np.array_equal(navL.values, nav.values) and len(lgL) == len(tr) and np.array_equal(lgL['pnl'].values, tr['pnl'].values))
acc['logged_engine_cost_totals_match'] = bool(abs(ORD['fee'].sum() - stL['fee']) < 1e-4 and abs(ORD['tax'].sum() - stL['tax']) < 1e-4
                                              and abs(ORD['slip'].sum() - stL['slip']) < 1e-4 and abs(E50L['cost'].sum() - stL['e50_cost']) < 1e-4)
log('驗收 A3 記帳版引擎與 longtool.run() 逐位相同：', acc['logged_engine_bitwise_equal'], '；逐筆成本加總＝引擎計數：', acc['logged_engine_cost_totals_match'])
assert acc['logged_engine_bitwise_equal'] and acc['logged_engine_cost_totals_match']
OUT['acceptance'] = acc
OUT['engine_stats'] = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.stats.items()}

IDX = P.IDX
ORD['date'] = IDX[ORD['t'].values]; E50L['date'] = IDX[E50L['t'].values]
DAY['date'] = IDX[DAY['t'].values]; DAY = DAY.set_index('date')
navs = nav.copy()
rS = navs.pct_change().iloc[1:]
e50 = pd.Series(P.E50, index=IDX)
rB = e50.pct_change().reindex(rS.index)
dly = r.daily

# ================================================================ ① 成本
log('== ① 成本')
cum = DAY[['fee', 'tax', 'slip', 'e50c']].copy()
cum.loc[IDX[P.t0]] = 0.0
cum = cum.sort_index()
dcost = cum.diff().iloc[1:]                                   # 每日成本（元）
stock_ord = ORD.copy()
stock_ord['slip_tick'] = stock_ord['slip'] - stock_ord['slip_x']
stock_ord['year'] = stock_ord['date'].dt.year
E50L['year'] = E50L['date'].dt.year
ye = navs.groupby(navs.index.year).last()
start_nav = {}
prev = float(navs.iloc[0])
for y, v in ye.items():
    start_nav[int(y)] = prev; prev = float(v)
avg_nav = navs.groupby(navs.index.year).mean()
yearly_cost = {}
for y in sorted(start_nav):
    o = stock_ord[stock_ord['year'] == y]; e = E50L[E50L['year'] == y]
    s0 = start_nav[y]
    buys = o.loc[o.side == 'B', 'notional'].sum(); sells = o.loc[o.side.isin(['S', 'T']), 'notional'].sum()
    tot = o['fee'].sum() + o['tax'].sum() + o['slip'].sum() + e['cost'].sum()
    yearly_cost[y] = dict(
        start_nav=round(s0), fee_pct=o['fee'].sum() / s0 * 100, tax_pct=o['tax'].sum() / s0 * 100,
        slip_tick_pct=o['slip_tick'].sum() / s0 * 100, slip_x03_pct=o['slip_x'].sum() / s0 * 100, e50_pct=e['cost'].sum() / s0 * 100,
        total_pct_of_start=tot / s0 * 100, total_pct_of_avg=tot / avg_nav[y] * 100,
        stock_turnover_one_side=(buys + sells) / 2 / avg_nav[y], stock_buys_over_avg=buys / avg_nav[y],
        e50_turnover_one_side=e['notional'].sum() / 2 / avg_nav[y], n_buy=int((o.side == 'B').sum()), n_sell=int((o.side == 'S').sum()), n_trim=int((o.side == 'T').sum()),
        net_ret_pct=(float(ye[y]) / s0 - 1) * 100)
    yearly_cost[y] = {k: r4(v) for k, v in yearly_cost[y].items()}

# 毛報酬（把每日成本加回：r_gross = r_net + cost_t / nav_{t-1}；近似，不含成本省下後的複利再投資）
dc_tot = dcost.sum(axis=1).reindex(rS.index).fillna(0.0)
rG = rS + dc_tot / navs.shift(1).reindex(rS.index)


def period_cost(a, b):
    o = stock_ord[(stock_ord['date'] >= a) & (stock_ord['date'] <= b)]; e = E50L[(E50L['date'] >= a) & (E50L['date'] <= b)]
    nv = sl(navs, a, b); n_y = len(nv) / ANN
    tot = {'手續費': o['fee'].sum(), '證交稅': o['tax'].sum(), '滑價_半跳動點': o['slip_tick'].sum(), '滑價_額外0.3%': o['slip_x'].sum(), '0050_換手成本': e['cost'].sum()}
    S = sum(tot.values())
    buys = o.loc[o.side == 'B', 'notional'].sum(); sells = o.loc[o.side.isin(['S', 'T']), 'notional'].sum()
    rs = sl(rS, a, b); rg = sl(rG, a, b)
    # 每年成本占「當日淨值」比例的平均＝每日成本÷前一日淨值加總÷年數
    drag = float((sl(dc_tot, a, b) / navs.shift(1).reindex(rS.index).loc[pd.Timestamp(a):pd.Timestamp(b)]).sum() / n_y * 100)
    return dict(share_of_total_cost={k: r4(v / S * 100, 2) for k, v in tot.items()},
                trim_share_of_stock_notional_sold=r4(o.loc[o.side == 'T', 'notional'].sum() / max(sells, 1) * 100, 2),
                cost_drag_pct_per_year=r4(drag, 3),
                stock_turnover_one_side_per_year=r4((buys + sells) / 2 / nv.mean() / n_y, 3),
                e50_turnover_one_side_per_year=r4(e['notional'].sum() / 2 / nv.mean() / n_y, 3),
                net_CAGR=r4(ann(rs) * 100, 3), gross_CAGR_approx=r4(ann(rg) * 100, 3), gap_pp=r4((ann(rg) - ann(rs)) * 100, 3))


cost_periods = {k: period_cost(a, b) for k, (a, b) in PERIODS.items()}

# 真正換成本口徑重跑（描述性敏感度，不是新規則；同一引擎、同一名單規則）
log('  成本口徑重跑：zero／light／oddlot／stress05')
sens = {}
for ck in ('zero', 'light', 'strict', 'oddlot', 'stress05', 'strict_x2'):
    if ck == 'strict':
        nv_ = nav
    elif ck == 'strict_x2':
        nv_ = r2.nav
    else:
        nv_, _, _, _, _, _ = run_logged(ck)
    rr = nv_.pct_change().iloc[1:]
    sens[ck] = {p: r4(ann(sl(rr, a, b)) * 100, 3) for p, (a, b) in PERIODS.items()}
    sens[ck]['MDD_全期'] = r4(LB._dd(nv_)[0] * 100, 2)
    sens[ck]['final_nav'] = round(float(nv_.iloc[-1]))
for p in PERIODS:
    sens.setdefault('x2_minus_strict_pp', {})[p] = r4(sens['strict_x2'][p] - sens['strict'][p], 3)
    sens.setdefault('strict_minus_zero_pp', {})[p] = r4(sens['strict'][p] - sens['zero'][p], 3)
    sens.setdefault('per_0.1pct_slip_pp', {})[p] = r4((sens['stress05'][p] - sens['light'][p]) / 5, 3)
b50 = {p: r4(ann(sl(rB, a, b)) * 100, 3) for p, (a, b) in PERIODS.items()}
sens['0050'] = b50

# 逐筆交易的成本歸屬
trj = tr.copy()
trj['ent_date'] = IDX[trj['ent_t'].values]; trj['exit_date'] = IDX[trj['exit_t'].values]
key_b = stock_ord[stock_ord.side == 'B'].set_index(['t', 'j'])
cst_list = []; buy_not = []; minfee_hit = []; odd = []; px_ent = []
o_s = stock_ord[stock_ord.side.isin(['S', 'T'])]
grp = {k: g for k, g in o_s.groupby('j')}
for _, x in trj.iterrows():
    b = key_b.loc[(int(x.ent_t), int(x.j))]
    c = b['fee'] + b['slip']
    g = grp.get(int(x.j))
    if g is not None:
        m = g[(g['t'] > x.ent_t) & (g['t'] <= x.exit_t)]
        c += (m['fee'] + m['tax'] + m['slip']).sum()
    cst_list.append(c); buy_not.append(b['notional']); px_ent.append(b['px'])
    minfee_hit.append(bool(b['fee'] <= s10lib.MINFEE + 1e-9)); odd.append(bool(int(b['sh']) % 1000 != 0))
trj['rt_cost'] = cst_list; trj['buy_notional'] = buy_not; trj['px_ent'] = px_ent; trj['minfee'] = minfee_hit; trj['odd'] = odd
trj['nav_pre'] = navs.reindex(IDX[trj['ent_t'].values - 1]).values
trj['c'] = trj['pnl'] / trj['nav_pre']                         # 對帳戶的貢獻（占進場前一日淨值）
trj['cost_pct_pos'] = trj['rt_cost'] / trj['buy_notional']
trj['pos_w'] = trj['buy_notional'] / trj['nav_pre']
trj['gross_pnl'] = trj['pnl'] + trj['rt_cost']


def bucket_table(col, edges, labels, df):
    out = {}
    cat = pd.cut(df[col], edges, labels=labels, right=False)
    totc = df['rt_cost'].sum(); totp = df['pnl'].sum(); totcc = df['c'].sum()
    for lab in labels:
        g = df[cat == lab]
        if not len(g):
            continue
        out[lab] = dict(n=int(len(g)), share_n=r4(len(g) / len(df) * 100, 2), share_cost=r4(g['rt_cost'].sum() / totc * 100, 2),
                        mean_cost_pct_of_pos=r4(g['cost_pct_pos'].mean() * 100, 3), mean_ret=r4(g['ret'].mean() * 100, 2), median_ret=r4(g['ret'].median() * 100, 2),
                        win=r4((g['pnl'] > 0).mean() * 100, 1), sum_contrib_pct_nav=r4(g['c'].sum() * 100, 2), share_contrib=r4(g['c'].sum() / totcc * 100, 2),
                        share_pnl_twd=r4(g['pnl'].sum() / totp * 100, 2), cost_over_gross_pnl=r4(g['rt_cost'].sum() / max(g['gross_pnl'].sum(), 1e-9) * 100, 1) if g['gross_pnl'].sum() > 0 else None)
    return out


drivers = {}
for p, (a, b) in PERIODS.items():
    df = trj[(trj['ent_date'] >= a) & (trj['ent_date'] <= b)]
    drivers[p] = dict(
        n=int(len(df)), mean_hold=r4(df['hold_days'].mean(), 1), median_hold=r4(df['hold_days'].median(), 1),
        trades_per_year=r4(len(df) / (len(sl(navs, a, b)) / ANN), 1),
        mean_cost_pct_of_pos=r4(df['cost_pct_pos'].mean() * 100, 3),
        hold=bucket_table('hold_days', [0, 21, 26, 45, 70, 130, 10000], ['≤20日', '21-25日', '26-44日', '45-69日', '70-129日', '≥130日'], df),
        price=bucket_table('px_ent', [0, 20, 50, 100, 300, 1e9], ['<20元', '20-50元', '50-100元', '100-300元', '≥300元'], df),
        pos_w=bucket_table('pos_w', [0, 0.04, 0.06, 0.08, 1], ['<4%淨值', '4-6%', '6-8%', '≥8%'], df),
        minfee=dict(n=int(df['minfee'].sum()), share_n=r4(df['minfee'].mean() * 100, 2)),
        odd=dict(n=int(df['odd'].sum()), share_n=r4(df['odd'].mean() * 100, 2)),
        cost_over_gross_pnl_all=r4(df['rt_cost'].sum() / df['gross_pnl'].sum() * 100, 2))
# 拉回減碼（底倉帶狀）成本
trim = stock_ord[stock_ord.side == 'T']
OUT['cost'] = dict(
    note='成本＝手續費（0.0399%、最低 20 元）＋證交稅 0.3%（賣出）＋滑價（半個跳動點＋額外 0.3%，每邊）；0050 換手含手續費、ETF 稅 0.1%、半跳動點。逐筆來自記帳版引擎（與原引擎逐位相同）。'
         '毛報酬＝把每日成本加回當日報酬的近似（不含省下成本後的複利）；另附真正以零成本重跑（名單相同、但整股與現金路徑會略不同）。',
    yearly=yearly_cost, periods=cost_periods, sensitivity_rerun=sens, drivers=drivers,
    trim=dict(n_orders=int(len(trim)), notional=round(trim['notional'].sum()), cost=round((trim['fee'] + trim['tax'] + trim['slip']).sum()),
              cost_share_of_all=r4((trim['fee'] + trim['tax'] + trim['slip']).sum() / (stock_ord[['fee', 'tax', 'slip']].sum().sum() + E50L['cost'].sum()) * 100, 2)),
    blocked=dict(blk_lot=r.stats.get('blk_lot'), blk_min=r.stats.get('blk_min'), blk_limup=r.stats.get('blk_limup'), blk_cap=r.stats.get('blk_cap'),
                 shrunk=r.stats.get('shrunk'), odd_buys=r.stats.get('odd_buys'), sell_defer_limdn=r.stats.get('sell_defer_limdn')))

# ================================================================ ② 多空環境
log('== ② 多空環境')
E = pd.Series(P.E50, index=IDX)
ma200 = E.rolling(200, min_periods=200).mean()
st_ma = (E > ma200).shift(1)                                  # t 日的狀態用 t−1 收盤判斷（事前可知）
st_ma = st_ma.where(ma200.shift(1).notna())
r12 = (E / E.shift(245) - 1).shift(1)
st_12 = (r12 > 0).where(r12.notna())
STATES = {'0050_vs_MA200': st_ma.reindex(rS.index), '0050_12m_ret': st_12.reindex(rS.index)}


def regime_stats(rs, rb):
    n = len(rs)
    if n < 5:
        return dict(n=n)
    ex = np.log1p(rs.values) - np.log1p(rb.values)
    down = rb < 0
    beta = float(np.cov(rs.values, rb.values, ddof=1)[0, 1] / np.var(rb.values, ddof=1))
    alpha_ann = float((rs.mean() - beta * rb.mean()) * ANN)
    # 月勝率：以日報酬併成月
    ms = (1 + rs).groupby(rs.index.to_period('M')).prod() - 1
    mb = (1 + rb).groupby(rb.index.to_period('M')).prod() - 1
    return dict(n_days=n, CAGR_surge=r4(ann(rs) * 100, 2), CAGR_0050=r4(ann(rb) * 100, 2), excess_pp=r4((ann(rs) - ann(rb)) * 100, 2),
                sum_log_excess=r4(float(ex.sum()), 4), daily_win_vs_0050=r4(float((rs.values > rb.values).mean()) * 100, 1),
                monthpiece_win_vs_0050=r4(float((ms.values > mb.values).mean()) * 100, 1), n_monthpieces=int(len(ms)),
                MDD_surge_chained=r4(mdd_of_returns(rs) * 100, 2), MDD_0050_chained=r4(mdd_of_returns(rb) * 100, 2),
                beta=r4(beta, 3), alpha_ann_pct=r4(alpha_ann * 100, 2),
                down_capture=r4(float(rs[down].mean() / rb[down].mean()), 3) if down.any() else None,
                up_capture=r4(float(rs[~down].mean() / rb[~down].mean()), 3) if (~down).any() else None)


regimes = {}
for sn, s in STATES.items():
    regimes[sn] = {}
    for p, (a, b) in PERIODS.items():
        ss = sl(s, a, b); rs_ = sl(rS, a, b); rb_ = sl(rB, a, b)
        blk = {}
        tot_ex = float((np.log1p(rs_) - np.log1p(rb_)).sum())
        for lab, val in (('多頭', 1.0), ('空頭', 0.0)):
            m = ss == val
            blk[lab] = regime_stats(rs_[m], rb_[m]); blk[lab]['share_days'] = r4(float(m.mean()) * 100, 1)
            blk[lab]['share_of_total_log_excess'] = r4(blk[lab]['sum_log_excess'] / tot_ex * 100, 1) if 'sum_log_excess' in blk[lab] else None
        blk['未分類天數'] = int(ss.isna().sum())
        blk['total_log_excess'] = r4(tot_ex, 4)
        regimes[sn][p] = blk
# 七段空頭（段內口徑）
bears = {}
bS = LB.bears(navs); bB = LB.bears(e50.loc[navs.index[0]:])
for k, (a, b) in LB.BEARS.items():
    rs_ = sl(rS, a, b); rb_ = sl(rB, a, b)
    sf = dly['stockfrac'].shift(1).reindex(rs_.index)
    bears[k] = dict(window=[a, b], MDD_surge=r4(bS[k]['mdd'] * 100, 2), MDD_0050=r4(bB[k]['mdd'] * 100, 2), MDD_diff_pp=r4((bS[k]['mdd'] - bB[k]['mdd']) * 100, 2),
                    seg_ret_surge=r4(bS[k]['seg_ret'] * 100, 2), seg_ret_0050=r4(bB[k]['seg_ret'] * 100, 2), seg_excess_pp=r4((bS[k]['seg_ret'] - bB[k]['seg_ret']) * 100, 2),
                    beta=r4(float(np.cov(rs_, rb_, ddof=1)[0, 1] / np.var(rb_, ddof=1)), 3),
                    down_capture=r4(float(rs_[rb_ < 0].mean() / rb_[rb_ < 0].mean()), 3), mean_stockfrac=r4(float(sf.mean()) * 100, 1),
                    surge_peak=bS[k]['peak'], surge_trough=bS[k]['trough'])
# 全期 beta／超額回歸
OUT['regime'] = dict(note='狀態用前一交易日收盤判斷（0050 含息還原收盤＞200 日均線；0050 近 245 交易日報酬＞0），t 日報酬歸入 t−1 的狀態；2007 年資料暖機，2008 起無未分類日。'
                          'CAGR＝該狀態所有日報酬連乘後 245 日年化；MDD＝只把該狀態的日子接起來的回撤（不是真實帳戶回撤）；月勝率＝每月在該狀態的日子併成一段比較。'
                          'down_capture＝0050 下跌日 SURGE 平均日報酬÷0050 平均日報酬（<1＝跌得比較少）。',
                     states=regimes, bears=bears,
                     overall={p: regime_stats(sl(rS, a, b), sl(rB, a, b)) for p, (a, b) in PERIODS.items()})

# ================================================================ ③ 集中度
log('== ③ 集中度')
from s75lib import cslib  # noqa: E402,F401


def conc(df, a, b):
    df = df.sort_values('pnl', ascending=False)
    tot = df['pnl'].sum(); pos_ = df.loc[df.pnl > 0, 'pnl'].sum(); n = len(df)
    o = dict(n=int(n), total_pnl=round(float(tot)), gross_profit=round(float(pos_)), gross_loss=round(float(df.loc[df.pnl <= 0, 'pnl'].sum())),
             win_rate=r4(float((df.pnl > 0).mean()) * 100, 1), profit_factor=r4(float(pos_ / -df.loc[df.pnl <= 0, 'pnl'].sum()), 2))
    for lab, k in (('top1pct', max(1, int(round(n * 0.01)))), ('top5pct', max(1, int(round(n * 0.05)))), ('top10', 10), ('top20', 20)):
        o[lab] = dict(k=k, share_total_pnl_twd=r4(df['pnl'].iloc[:k].sum() / tot * 100, 1),
                      share_gross_profit_twd=r4(df['pnl'].iloc[:k].sum() / pos_ * 100, 1))
    # 規模中性版（占進場前淨值的貢獻 c）——避免後期淨值大 50 倍讓 2024～2026 的元損益自動霸榜
    dc = df.sort_values('c', ascending=False); totc = dc['c'].sum()
    for lab, k in (('top1pct', max(1, int(round(n * 0.01)))), ('top5pct', max(1, int(round(n * 0.05)))), ('top10', 10), ('top20', 20)):
        o[lab]['share_total_contrib_navnorm'] = r4(dc['c'].iloc[:k].sum() / totc * 100, 1)
    # 扣掉前 10 大贏家（規模中性排序）後的年化：該筆改成「同金額同期間持有 0050」或「持現金」
    d0 = navs.index[navs.index < pd.Timestamp(a)]
    base_day = d0[-1] if len(d0) else navs.index[0]
    seg = navs.loc[base_day:pd.Timestamp(b)]
    n_days = len(seg) - 1
    G = float(seg.iloc[-1] / seg.iloc[0])
    for kk in (10, 20):
        top = dc.iloc[:kk]
        r50 = (P.E50O[np.minimum(top['exit_t'].values, P.T - 1)] / P.E50O[top['ent_t'].values] - 1)
        alt = top['buy_notional'].values / top['nav_pre'].values * r50
        f50 = float(np.prod((1 + alt) / (1 + top['c'].values))); fcash = float(np.prod(1 / (1 + top['c'].values)))
        o[f'ex_top{kk}'] = dict(CAGR=r4((G ** (ANN / n_days) - 1) * 100, 2), CAGR_ex_replace_0050=r4(((G * f50) ** (ANN / n_days) - 1) * 100, 2),
                                CAGR_ex_replace_cash=r4(((G * fcash) ** (ANN / n_days) - 1) * 100, 2))
    o['top10_list_navnorm'] = [dict(code=str(x.code), ent=str(x.ent_date.date()), exit=str(x.exit_date.date()), ret=r4(x.ret * 100, 1), contrib_pct_nav=r4(x.c * 100, 2),
                                    pnl=round(float(x.pnl))) for x in dc.iloc[:10].itertuples()]
    o['top10_list_twd'] = [dict(code=str(x.code), ent=str(x.ent_date.date()), exit=str(x.exit_date.date()), ret=r4(x.ret * 100, 1), contrib_pct_nav=r4(x.c * 100, 2),
                                pnl=round(float(x.pnl))) for x in df.iloc[:10].itertuples()]
    return o


concentration = {p: conc(trj[(trj['ent_date'] >= a) & (trj['ent_date'] <= b)], a, b) for p, (a, b) in PERIODS.items()}
# 逐年（依出場年）、逐股、產業
trj['exit_year'] = trj['exit_date'].dt.year
yr = {}
for y, g in trj.groupby('exit_year'):
    yr[int(y)] = dict(n=int(len(g)), sum_pnl=round(float(g.pnl.sum())), sum_contrib_pct_nav=r4(g.c.sum() * 100, 2), win=r4((g.pnl > 0).mean() * 100, 1),
                      best=str(g.loc[g.c.idxmax(), 'code']), best_contrib=r4(g.c.max() * 100, 2), top3_share_of_year_contrib=r4(g.c.nlargest(3).sum() / g.c.sum() * 100, 1) if g.c.sum() > 0 else None,
                      acct_ret=r4(LB.yearly(navs)[int(y)] * 100, 2), e50_ret=r4(LB.yearly(e50.loc[navs.index[0]:])[int(y)] * 100, 2))
sl_ = pd.read_csv('/home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv', dtype={'code': str}).drop_duplicates('code').set_index('code')['industry']
PREFIX_IND = {'11': '水泥工業', '12': '食品工業', '13': '塑膠工業', '14': '紡織纖維', '15': '電機機械', '16': '電器電纜', '17': '化學工業', '18': '玻璃陶瓷', '19': '造紙工業',
              '20': '鋼鐵工業', '21': '橡膠工業', '22': '汽車工業', '25': '建材營造業', '26': '航運業', '27': '觀光餐旅', '28': '金融保險業', '29': '貿易百貨業', '99': '其他業'}


def ind_of(c):
    c = str(c)
    if c in sl_.index and isinstance(sl_[c], str):
        return sl_[c]
    return PREFIX_IND.get(c[:2], '未知（已下市、無法回推）')


trj['industry'] = trj['code'].map(ind_of)
stk = trj.groupby('code').agg(n=('pnl', 'size'), pnl=('pnl', 'sum'), c=('c', 'sum'), industry=('industry', 'first')).sort_values('c', ascending=False)
totc = trj['c'].sum()
by_stock = dict(n_stocks=int(len(stk)), top10_stock_share_contrib=r4(stk['c'].iloc[:10].sum() / totc * 100, 1),
                top10_stock_share_pnl_twd=r4(stk.sort_values('pnl', ascending=False)['pnl'].iloc[:10].sum() / trj['pnl'].sum() * 100, 1),
                share_stocks_net_negative=r4(float((stk['c'] < 0).mean()) * 100, 1),
                top15=[dict(code=str(c), industry=x.industry, n=int(x.n), contrib_pct_nav=r4(x.c * 100, 2), pnl=round(float(x.pnl))) for c, x in stk.iloc[:15].iterrows()])
ind = trj.groupby('industry').agg(n=('pnl', 'size'), c=('c', 'sum'), pnl=('pnl', 'sum')).sort_values('c', ascending=False)
by_ind = {k: dict(n=int(x.n), share_n=r4(x.n / len(trj) * 100, 1), share_contrib=r4(x.c / totc * 100, 1), share_pnl_twd=r4(x.pnl / trj['pnl'].sum() * 100, 1)) for k, x in ind.iterrows()}
top20c = trj.sort_values('c', ascending=False).iloc[:20]; top20p = trj.sort_values('pnl', ascending=False).iloc[:20]
winners = dict(top20_navnorm_by_year=top20c['ent_date'].dt.year.value_counts().sort_index().to_dict(),
               top20_navnorm_by_industry=top20c['industry'].value_counts().to_dict(),
               top20_twd_by_year=top20p['ent_date'].dt.year.value_counts().sort_index().to_dict(),
               top20_twd_by_industry=top20p['industry'].value_counts().to_dict(),
               all_trades_by_industry_share={k: r4(v * 100, 1) for k, v in trj['industry'].value_counts(normalize=True).items()},
               top20_navnorm_pre2014=int((top20c['ent_date'] < '2014-01-01').sum()))
winners = {k: ({(int(a) if isinstance(a, np.integer) else a): (float(b) if isinstance(b, (float, np.floating)) else int(b)) for a, b in v.items()} if isinstance(v, dict) else v) for k, v in winners.items()}
OUT['concentration'] = dict(
    note='損益＝出場淨額−買進總成本（已扣成本；含 8 筆期末未平倉以 2026-10-22 收盤估值）。元損益受淨值成長 50 倍影響，後期自然較大；'
         '另給「規模中性」版：每筆損益÷進場前一日帳戶淨值（＝對帳戶的貢獻）。期間依進場日歸屬。扣前 N 大贏家的年化為近似：'
         '把該筆對帳戶的乘數 (1+c) 換成同金額同期間持有 0050（或現金）的乘數，其餘路徑不變。產業別＝tw-stock-screener stock_list.csv 現行分類往回套（非時點資料，'
         '2014 年前尤其不準；已下市電子股無法回推記為未知）。',
    periods=concentration, by_exit_year=yr, by_stock=by_stock, by_industry=by_ind, winners=winners)

# ================================================================ ④ 其他
log('== ④ 其他')
Bn = dly['B'] / dly['navC']
sat_idle = 1 - dly['stockfrac'] / (1 - Bn)
npos = dly['npos']
other = {}
for p, (a, b) in PERIODS.items():
    si = sl(sat_idle, a, b); npp = sl(npos, a, b); sf = sl(dly['stockfrac'], a, b)
    other[p] = dict(mean_sat_idle_pct=r4(float(si.mean()) * 100, 1), median_sat_idle_pct=r4(float(si.median()) * 100, 1),
                    mean_stockfrac_pct=r4(float(sf.mean()) * 100, 1), mean_npos=r4(float(npp.mean()), 2),
                    npos_dist_pct={lab: r4(float(m.mean()) * 100, 1) for lab, m in (('0檔', npp == 0), ('1-2檔', (npp >= 1) & (npp <= 2)), ('3-5檔', (npp >= 3) & (npp <= 5)),
                                                                                    ('6-9檔', (npp >= 6) & (npp <= 9)), ('10檔', npp >= 10))})
sat_by_year = {int(y): dict(sat_idle=r4(float(g.mean()) * 100, 1), npos=r4(float(npos.loc[g.index].mean()), 2)) for y, g in sat_idle.groupby(sat_idle.index.year)}
# 名單大小（每月訊號名單檔數）
sig_n = pd.Series([len(s['targets'].split()) if s['targets'] else 0 for s in r.signals], index=pd.to_datetime([s['sig_date'] for s in r.signals]))
other['signal_list_size'] = {p: dict(mean=r4(float(sl(sig_n, a, b).mean()), 2), share_months_zero=r4(float((sl(sig_n, a, b) == 0).mean()) * 100, 1),
                                     share_months_le3=r4(float((sl(sig_n, a, b) <= 3).mean()) * 100, 1)) for p, (a, b) in PERIODS.items()}
# 進出場時點：訊號日收盤→執行日開盤的跳空、執行日開盤→收盤
bO = stock_ord[stock_ord.side == 'B']
gap_in = P.O[bO['t'].values, bO['j'].values] / P.C[bO['t'].values - 1, bO['j'].values] - 1
day_in = P.C[bO['t'].values, bO['j'].values] / P.O[bO['t'].values, bO['j'].values] - 1
sO = stock_ord[stock_ord.side == 'S']
gap_out = P.O[sO['t'].values, sO['j'].values] / P.C[sO['t'].values - 1, sO['j'].values] - 1
day_out = P.C[sO['t'].values, sO['j'].values] / P.O[sO['t'].values, sO['j'].values] - 1
ok = lambda x: x[np.isfinite(x)]
bdate = bO['date'].values; sdate = sO['date'].values
timing = {}
for p, (a, b) in PERIODS.items():
    mb = (bdate >= np.datetime64(a)) & (bdate <= np.datetime64(b)); ms = (sdate >= np.datetime64(a)) & (sdate <= np.datetime64(b))
    timing[p] = dict(buy_gap_sigclose_to_open_mean=r4(float(np.nanmean(gap_in[mb])) * 100, 3), buy_gap_median=r4(float(np.nanmedian(gap_in[mb])) * 100, 3),
                     buy_open_to_close_mean=r4(float(np.nanmean(day_in[mb])) * 100, 3),
                     sell_gap_prevclose_to_open_mean=r4(float(np.nanmean(gap_out[ms])) * 100, 3), sell_open_to_close_mean=r4(float(np.nanmean(day_out[ms])) * 100, 3),
                     n_buy=int(mb.sum()), n_sell=int(ms.sum()))
other['timing'] = timing
other['sat_idle_by_year'] = sat_by_year

# 20 條路徑（5 本金 × 位移 0～3）離散度
log('  20 條路徑')
import s75lib as K  # noqa: E402
paths = {}
for s in K.SHIFTS:
    for cap in K.CAPS:
        rr = T.run(shift=s, capital=cap)
        rp = rr.nav.pct_change().iloc[1:]
        paths[f'{int(cap / 1e4)}萬|+{s}'] = dict({p: ann(sl(rp, a, b)) * 100 for p, (a, b) in PERIODS.items()},
                                                 MDD=float(LB._dd(rr.nav)[0]) * 100, yearly={y: v * 100 for y, v in LB.yearly(rr.nav).items()})
        del rr; gc.collect()
pd_ = pd.DataFrame({k: {p: v[p] for p in list(PERIODS) + ['MDD']} for k, v in paths.items()}).T
yrs = pd.DataFrame({k: v['yearly'] for k, v in paths.items()}).T
other['paths20'] = dict(summary={c: dict(median=r4(float(pd_[c].median()), 2), min=r4(float(pd_[c].min()), 2), max=r4(float(pd_[c].max()), 2),
                                         p25=r4(float(pd_[c].quantile(.25)), 2), p75=r4(float(pd_[c].quantile(.75)), 2), range_pp=r4(float(pd_[c].max() - pd_[c].min()), 2))
                                     for c in pd_.columns},
                        by_shift_median={f'+{s}': {p: r4(float(pd_.loc[[i for i in pd_.index if i.endswith(f'+{s}')], p].median()), 2) for p in PERIODS} for s in K.SHIFTS},
                        by_capital_median={f'{int(c / 1e4)}萬': {p: r4(float(pd_.loc[[i for i in pd_.index if i.startswith(f'{int(c / 1e4)}萬|')], p].median()), 2) for p in PERIODS} for c in K.CAPS},
                        yearly_range_pp={int(y): r4(float(yrs[y].max() - yrs[y].min()), 2) for y in yrs.columns},
                        yearly_median={int(y): r4(float(yrs[y].median()), 2) for y in yrs.columns},
                        paths={k: {kk: r4(vv, 2) for kk, vv in v.items() if kk != 'yearly'} for k, v in paths.items()})
OUT['other'] = other

# 成績單（參考）
OUT['scorecard'] = dict(surge={p: r4(ann(sl(rS, a, b)) * 100, 3) for p, (a, b) in PERIODS.items()}, e0050=b50,
                        MDD_surge=r4(LB._dd(navs)[0] * 100, 2), MDD_0050=r4(LB._dd(e50.loc[navs.index[0]:])[0] * 100, 2))
OUT['meta'] = dict(task='SURGE-DIAG', trials_added=0, ann_days=ANN, periods=PERIODS, runtime_s=round(time.time() - T0, 1), maxrss_mb=rss(),
                   engine_sha_longtool=T.SRC_SHA['simulate_lt'], engine_sha_logged=hashlib.sha256(SRC2.encode()).hexdigest(),
                   src_sha={'longtool.py': sha(AG / 'long_tool/longtool.py'), 'longlib.py': sha(AG / 'long_base_v3/longlib.py'),
                            'base_daily_v3.csv.gz': sha(AG / 'long_base_v3/base_daily_v3.csv.gz'), 'diag.py': sha(__file__)},
                   generated_utc=time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()))
(HERE / 'results.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))
log('== 完成', OUT['meta']['runtime_s'], '秒，峰值', rss(), 'MB')
