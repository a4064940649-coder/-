# REP-S147 獨立重現：蒙地卡羅。依 S147 SPEC.txt B 節自行重寫，未讀 S147 程式碼。
# 種子刻意與 S147 不同（獨立性）：基底 914700。
import gzip, csv, json, os, datetime as dt
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.abspath(os.path.join(HERE, '..', '..'))
NS = 10000
nv = list(csv.DictReader(gzip.open('/home/user/-/xq_scripts/site/navs_official.csv.gz', 'rt')))
dates = [r['date'] for r in nv]; D = [dt.date.fromisoformat(d) for d in dates]; di = {d: i for i, d in enumerate(dates)}
N = np.array([float(r['E0|W10_70']) for r in nv]); E = np.array([float(r['0050']) for r in nv])
T = len(N); r = N[1:] / N[:-1] - 1
i18 = max(i for i, d in enumerate(D) if d.year == 2018)
yrs_full = (D[-1] - D[0]).days / 365.25; yrs19 = (D[-1] - D[i18]).days / 365.25
def mdd_rows(nav):   # nav: (..., T) 含起點
    return (nav / np.maximum.accumulate(nav, axis=-1) - 1).min(axis=-1)
def stats_from_ret(rr):   # rr: (n, T-1) 逐日報酬
    nav = np.concatenate([np.ones((rr.shape[0], 1)), np.cumprod(1 + rr, axis=1)], axis=1)
    return nav[:, -1] ** (1 / yrs_full) - 1, (nav[:, -1] / nav[:, i18]) ** (1 / yrs19) - 1, mdd_rows(nav)
base_full, base19, base_dd = [float(x[0]) for x in stats_from_ret(r[None, :])]
out = dict(base=dict(full=base_full, since2019=base19, mdd=base_dd, n_days=T))
def q(x): return [float(v) for v in np.percentile(x, [5, 50, 95])]

# ---------- 交易 ----------
TR = list(csv.DictReader(open(os.path.join(R, 'agents/official_nav/out/trades_E0.csv'))))
P = np.load(os.path.join(R, 'agents/s147_wfa_mc/out/trade_paths.npz'), allow_pickle=True)['paths']   # 還原收盤 ÷ 進場日還原收盤
closed = [j for j, t in enumerate(TR) if t['why'] != 'open_end']
out['base']['n_closed'] = len(closed)
# 交叉核對：網站 trades.json 的已出場筆數（若結構可辨識）
C = np.zeros((len(TR), T - 1)); C50 = np.zeros((len(TR), T - 1)); BUY = np.zeros((len(TR), T - 1)); SELL = np.zeros((len(TR), T - 1))
path_chk = []
for j, t in enumerate(TR):
    a, b = di[t['ent_date']], di[t['exit_date']]; cost = float(t['cost']); pnl = float(t['pnl']); proc = float(t['proceeds'])
    p = P[j][:b - a + 1]; assert not np.isnan(p).any() and abs(p[0] - 1) < 1e-12
    cum = cost * (p - 1)                      # 進場日記 0
    if t['why'] != 'open_end': cum[-1] = pnl  # 出場日補到實際損益
    else: cum[-1] = pnl                       # 期末未出場：最後一日市值損益
    path_chk.append(cost * (p[-1] - 1) / cost - pnl / cost)
    d = np.diff(cum)                          # 第 a+1..b 日的當日損益
    C[j, a:b] = d / N[a:b]                    # 報酬索引 k ↔ 第 k+1 日，除以前一日淨值 N[k]
    e = cost * (E[a:b + 1] / E[a] - 1)
    C50[j, a:b] = np.diff(e) / N[a:b]
    BUY[j, a - 1] = cost / N[a - 1]
    if t['why'] != 'open_end': SELL[j, b - 1] = proc / N[b - 1]
out['path_vs_ret'] = dict(mean_gap=float(np.mean(path_chk)), p5=float(np.percentile(path_chk, 5)), p95=float(np.percentile(path_chk, 95)))
C = C[closed]; C50 = C50[closed]; nC = len(closed)

# ---------- B3 順序打亂 ----------
def block_perm(L, seed, replace=False):
    rng = np.random.default_rng(seed)
    blocks = [r[i:i + L] for i in range(0, len(r), L)]
    res = np.empty(NS)
    for s in range(NS):
        if replace:   # 複核者補充：有放回（循環區塊），期末淨值不固定
            st = rng.integers(0, len(r), size=len(blocks)); rr = np.concatenate([np.take(r, np.arange(x, x + L), mode='wrap') for x in st])[:len(r)]
        else:
            rr = np.concatenate([blocks[k] for k in rng.permutation(len(blocks))])
        nav = np.concatenate([[1.0], np.cumprod(1 + rr)]); res[s] = (nav / np.maximum.accumulate(nav) - 1).min()
    return dict(n_blocks=len(blocks), median=float(np.median(res)), shallow_p5=float(np.percentile(res, 95)), deep_p95=float(np.percentile(res, 5)),
                frac_deeper_than_hist=float((res < base_dd).mean()), frac_lt_40=float((res < -0.40).mean()), frac_lt_50=float((res < -0.50).mean()))
out['B3b_21'] = block_perm(21, 914702); out['B3c_126'] = block_perm(126, 914703)
out['extra_perm'] = {str(L): block_perm(L, 914710 + L) for L in (5, 10, 42, 63, 252)}
out['extra_boot_replace'] = {str(L): block_perm(L, 914800 + L, True) for L in (21, 63, 126)}
# B3a 交易順序
ret = np.array([float(TR[j]['ret']) for j in closed]); xd = [TR[j]['exit_date'] for j in closed]
o = np.argsort(np.array(xd), kind='stable'); g = 1 + 0.07 * ret[o]
def tmdd(gg):
    nav = np.concatenate([np.ones((gg.shape[0], 1)), np.cumprod(gg, axis=1)], axis=1); return mdd_rows(nav)
h = float(tmdd(g[None, :])[0]); rng = np.random.default_rng(914701)
sim = tmdd(np.array([rng.permutation(g) for _ in range(NS)]))
out['B3a'] = dict(hist=h, median=float(np.median(sim)), shallow_p5=float(np.percentile(sim, 95)), deep_p95=float(np.percentile(sim, 5)), frac_deeper=float((sim < h).mean()))

# ---------- B4 抽掉 10% ----------
def drop(seed, to0050, k=round(0.1 * nC)):
    rng = np.random.default_rng(seed); A = C - C50 if to0050 else C
    f = np.empty(NS); s19 = np.empty(NS); dd = np.empty(NS); mr = np.empty(NS)
    for c0 in range(0, NS, 500):
        M = np.zeros((500, nC))
        for i in range(500): M[i, rng.choice(nC, size=k, replace=False)] = 1
        a, b, c = stats_from_ret(r[None, :] - M @ A)
        f[c0:c0 + 500] = a; s19[c0:c0 + 500] = b; dd[c0:c0 + 500] = c; mr[c0:c0 + 500] = (M @ ret) / k
    return dict(full=q(f), since2019=q(s19), mdd_median=float(np.median(dd)), mdd_deep_p95=float(np.percentile(dd, 5)),
                d_since2019_median_pp=float((np.median(s19) - base19) * 100), d_full_median_pp=float((np.median(f) - base_full) * 100),
                frac_better=float((s19 > base19).mean()), corr_dropped_ret=float(np.corrcoef(mr, s19)[0, 1]))
out['B4_0050'] = drop(914704, True); out['B4c_cash'] = drop(914705, False)
zero = stats_from_ret(r[None, :] - 0 * C.sum(0)[None, :]); out['B4_drop0_maxdiff'] = float(abs(zero[1][0] - base19))
a = stats_from_ret((r - (C - C50).sum(0))[None, :]); b = stats_from_ret((r - C.sum(0))[None, :])
out['B4_drop_all'] = dict(to0050_since2019=float(a[1][0]), cash_since2019=float(b[1][0]))
e19 = (E[-1] / E[i18]) ** (1 / yrs19) - 1; out['e0050_since2019'] = float(e19)

# ---------- B5 滑價 ----------
rng = np.random.default_rng(914706); f = np.empty(NS); s19 = np.empty(NS); dd = np.empty(NS)
for c0 in range(0, NS, 500):
    U1 = rng.uniform(0, 0.006, size=(500, len(TR))); U2 = rng.uniform(0, 0.006, size=(500, len(TR)))
    a, b, c = stats_from_ret(r[None, :] - U1 @ BUY - U2 @ SELL)
    f[c0:c0 + 500] = a; s19[c0:c0 + 500] = b; dd[c0:c0 + 500] = c
fx = stats_from_ret((r - 0.003 * BUY.sum(0) - 0.003 * SELL.sum(0))[None, :])
out['B5'] = dict(full=q(f), since2019=q(s19), mdd_median=float(np.median(dd)), mdd_deep_p95=float(np.percentile(dd, 5)),
                 d_since2019_median_pp=float((np.median(s19) - base19) * 100), fixed_03=dict(full=float(fx[0][0]), since2019=float(fx[1][0]), mdd=float(fx[2][0])))
json.dump(out, open(os.path.join(HERE, 'rep_mc_results.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
