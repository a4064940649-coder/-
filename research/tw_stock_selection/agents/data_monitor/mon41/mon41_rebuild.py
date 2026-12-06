#!/usr/bin/env python3
"""MON-41 稽核 NEW-06：監控員自寫獨立重建（不 import 研究員任何程式：不用 mlib／run／posthoc／longlib）。
一律 python3 -I -B mon41_rebuild.py。只讀原始檔與 new06 的輸出檔，輸出只寫在本資料夾（mon41/）。
重建：GAPUP、GAP0、D1_MA200（嚴成本、成本×2、零成本）、0050 含息、定存；訊號、切換日、逐日淨值比對；
K1～K6、DSR（自寫 Bailey & López de Prado 式，N＝4548／4556／9 等）、七段空頭、逐年、空手段落與中和、安慰劑循環平移、
與 SURGE 相關及 50/50；驗證段每次切換的訊號邊際（gap(L)−gap(L−3)）。"""
import math, json, gzip, sys
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
OUT = RS / 'agents/data_monitor/mon41'
N6 = RS / 'agents/new06'
CBC = RS / 'raw/ext_macro/cbc'
END = pd.Timestamp('2026-10-22')
ANN = 245
FEE, MINFEE, TAX, SLIP = 0.001425 * 0.28, 20.0, 0.001, 0.001

# ---------------- 原始資料
m = pd.read_csv(CBC / '6024_貨幣總計數/EF17M01.csv.gz', dtype=str, encoding='utf-8-sig')
c1 = [c for c in m.columns if 'Ｍ１Ｂ' in c and '年增率' in c][0]
c2 = [c for c in m.columns if 'Ｍ２' in c and '年增率' in c][0]
per = pd.PeriodIndex([pd.Period(f'{s[:4]}-{s[5:]}', 'M') for s in m['期間']])
yo1 = pd.Series(pd.to_numeric(m[c1].replace('-', None), errors='coerce').values, index=per)
yo2 = pd.Series(pd.to_numeric(m[c2].replace('-', None), errors='coerce').values, index=per)
GAP = (yo1 - yo2)
# 期底版（只做邊際比較）
me = pd.read_csv(CBC / '6024_貨幣總計數/EF15M01.csv.gz', dtype=str, encoding='utf-8-sig')
pe = pd.PeriodIndex([pd.Period(f'{s[:4]}-{s[5:]}', 'M') for s in me['期間']])
GAPE = pd.Series(pd.to_numeric(me[[c for c in me.columns if 'Ｍ１Ｂ' in c and '年增率' in c][0]].replace('-', None), errors='coerce').values, index=pe) - \
       pd.Series(pd.to_numeric(me[[c for c in me.columns if 'Ｍ２' in c and '年增率' in c][0]].replace('-', None), errors='coerce').values, index=pe)

e = pd.read_csv(RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj']
e = e[e.index <= END].sort_index()
IDX = e.index; E = e.to_numpy(float); T = len(IDX)

dep = pd.read_csv(CBC / '10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz', encoding='utf-8-sig')
dep = dep[dep['銀行'] == '第一銀行'][['年月', '定存利率-一個月-機動']].dropna()
dps = pd.Series(dep['定存利率-一個月-機動'].astype(float).values,
                index=pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in dep['年月']])).sort_index()
mon = pd.PeriodIndex(IDX, freq='M')
rate_m = np.array([dps[dps.index <= p].iloc[-1] for p in mon]) / 100.0     # 當月牌告，缺月往前帶
R = (1 + rate_m) ** (1 / ANN) - 1

# ---------------- 執行日
t0 = int(np.where(IDX <= pd.Timestamp('2007-12-31'))[0][-1])
ex = [t0]
for p in pd.period_range('2008-01', '2026-10', freq='M'):
    ii = np.where(mon == p)[0]
    if len(ii) >= 2:
        ex.append(int(ii[1]))
ex = np.array(ex)


def sig_gapup(t, gap=GAP):
    L = mon[t] - 2
    return int(gap[L] > gap[L - 3])


def sig_gap0(t, gap=GAP):
    return int(gap[mon[t] - 2] > 0)


def sig_ma200(t):
    return int(E[t - 1] > E[t - 200:t].mean())


def run(target, k=1.0):
    """target: dict t->w(0/1)。回傳 nav、日權重、交易列表、成本合計。"""
    ve, vc = 0.0, 1e7; last = None
    nav = np.full(T, np.nan); wd = np.full(T, np.nan); trades = []; cs = 0.0; cur = 0.0
    for t in range(t0, T):
        if t > t0:
            ve *= E[t] / E[t - 1]; vc *= 1 + R[t]
        if t in target:
            w = target[t]
            if last is None or w != last:
                v = ve + vc; tr = w * v - ve
                if tr > 1e-9:
                    # 買進：x + k*max(FEE x,MIN) + k*SLIP x = 可用現金（若不夠）
                    x = tr
                    cost = lambda q: k * max(FEE * q, MINFEE) + k * SLIP * q
                    if x + cost(x) > vc:
                        x = vc / (1 + k * (FEE + SLIP))
                        if k * FEE * x < k * MINFEE:
                            x = (vc - k * MINFEE) / (1 + k * SLIP)
                    c = cost(x) if x > 0 else 0.0
                    ve += x; vc -= x + c
                    trades.append((IDX[t], 'buy', x, c)); cs += c
                elif tr < -1e-9:
                    x = -tr; c = k * max(FEE * x, MINFEE) + k * (TAX + SLIP) * x
                    ve -= x; vc += x - c
                    trades.append((IDX[t], 'sell', x, c)); cs += c
                last = w
            cur = last
        nav[t] = ve + vc; wd[t] = cur
    return pd.Series(nav[t0:], index=IDX[t0:]), pd.Series(wd[t0:], index=IDX[t0:]), trades, cs


def dsr(sr_ann, n, N, sk, ku, srv=0.25):
    nd = NormalDist(); sr = sr_ann / math.sqrt(ANN)
    em = 0.0 if N <= 1 else math.sqrt(srv / ANN) * ((1 - 0.5772156649) * nd.inv_cdf(1 - 1 / N) + 0.5772156649 * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr)))


WIN = {'train': ('2008-01-01', '2019-03-31'), 'valid': ('2019-04-01', '2026-10-31'), 'full': ('2008-01-01', '2026-10-31')}


def stats(nav, w, Ns=(4548,)):
    a, b = WIN[w]
    s = nav.dropna()
    pre = s[s.index < a]
    s = pd.concat([pre.iloc[-1:], s[(s.index >= a) & (s.index <= b)]])
    r = s.pct_change().iloc[1:]; n = len(r)
    cagr = (s.iloc[-1] / s.iloc[0]) ** (ANN / n) - 1
    dd = (s / s.cummax() - 1).min()
    sh = r.mean() / r.std(ddof=1) * math.sqrt(ANN)
    sk = float(r.skew()); ku = float(r.kurt() + 3)
    o = dict(CAGR=cagr, MDD=dd, Sharpe=sh, vol=r.std(ddof=1) * math.sqrt(ANN), n=n)
    for N in Ns:
        o[f'DSR_{N}'] = dsr(sh, n, N, sk, ku)
    return o


out = {}
lines = []
P = lambda *a: (print(*a), lines.append(' '.join(str(x) for x in a)))

# ---------------- 訊號與目標
tg = {'GAPUP': {int(t): sig_gapup(t) for t in ex}, 'GAP0': {int(t): sig_gap0(t) for t in ex}, 'D1_MA200': {int(t): sig_ma200(t) for t in ex}}
P(f'執行日 {len(ex)} 個；首 {IDX[ex[0]].date()}、次 {IDX[ex[1]].date()}、末 {IDX[ex[-1]].date()}；t0={IDX[t0].date()}')

# ---------------- 比對正式淨值
nm = pd.read_csv(N6 / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
navs = {}
cmp_rows = []
for cell in ['GAPUP', 'GAP0', 'D1_MA200']:
    for k, suf in [(1.0, ''), (2.0, '__x2'), (0.0, '__zero')]:
        nav, wd, trd, cs = run(tg[cell], k)
        navs[cell + suf] = nav
        if suf == '':
            navs[cell + '__w'] = wd; navs[cell + '__trades'] = trd; navs[cell + '__cost'] = cs
        col = cell + suf
        d = (nav - nm[col].reindex(nav.index)).abs()
        cmp_rows.append(dict(series=col, max_abs_diff_yuan=float(d.max()), final_mine=float(nav.iloc[-1]), final_official=float(nm[col].iloc[-1]),
                             weight_days_diff=int((wd != nm[cell + '__w'].reindex(wd.index)).sum()) if suf == '' else ''))
e50nav = pd.Series(1e7 * E[t0:] / E[t0], index=IDX[t0:])
cash = pd.Series(1e7 * np.r_[1.0, np.cumprod(1 + R[t0 + 1:])], index=IDX[t0:])
for col, s in [('E50', e50nav), ('CASH', cash)]:
    d = (s - nm[col].reindex(s.index)).abs()
    cmp_rows.append(dict(series=col, max_abs_diff_yuan=float(d.max()), final_mine=float(s.iloc[-1]), final_official=float(nm[col].iloc[-1]), weight_days_diff=''))
navs['E50'] = e50nav; navs['CASH'] = cash
pd.DataFrame(cmp_rows).to_csv(OUT / 'nav_compare.csv', index=False)
for r_ in cmp_rows:
    P('淨值比對', r_)

# 切換日比對
sw = pd.read_csv(N6 / 'switches_all.csv.gz', parse_dates=['date'])
for cell in ['GAPUP', 'GAP0', 'D1_MA200']:
    mine = [str(x[0].date()) for x in navs[cell + '__trades']]
    off = [str(d.date()) for d in sw[(sw.cell == cell) & (sw.amount > 0)]['date']]
    P(f'切換日比對 {cell}: 我 {len(mine)} 筆、正式 {len(off)} 筆（含金額>0）、相同={mine == off}')

# ---------------- 主要數字
NS = (4548, 4556, 4539, 9, 100, 1000)
tab = {}
for col in ['GAPUP', 'GAPUP__x2', 'GAPUP__zero', 'GAP0', 'GAP0__x2', 'D1_MA200', 'D1_MA200__x2', 'E50', 'CASH']:
    tab[col] = {w: stats(navs[col], w, NS) for w in WIN}
    t, v, f = tab[col]['train'], tab[col]['valid'], tab[col]['full']
    P(f'{col:12s} 訓練 {t["CAGR"]*100:6.2f}/{t["MDD"]*100:7.2f}/{t["Sharpe"]:.3f} 驗證 {v["CAGR"]*100:6.2f}/{v["MDD"]*100:7.2f}/{v["Sharpe"]:.3f} vol {v["vol"]*100:.1f} '
      f'全期 {f["CAGR"]*100:6.2f}/{f["MDD"]*100:7.2f}/{f["Sharpe"]:.3f} DSR驗證 N4548 {v["DSR_4548"]:.4f} N4556 {v["DSR_4556"]:.4f} N9 {v["DSR_9"]:.3f} N100 {v["DSR_100"]:.3f} N1000 {v["DSR_1000"]:.3f}')
ev = tab['E50']['valid']; gv = tab['GAPUP']['valid']; gx = tab['GAPUP__x2']['valid']
K = dict(K1=gv['Sharpe'] > ev['Sharpe'], K2=gv['MDD'] >= ev['MDD'] + 0.10, K3=gv['CAGR'] >= ev['CAGR'] - 0.05,
         K4=(gx['Sharpe'] > ev['Sharpe']) and (gx['MDD'] >= ev['MDD'] + 0.10) and (gx['CAGR'] >= ev['CAGR'] - 0.05), K5=gv['DSR_4548'] >= 0.95)

# ---------------- 空手段落、K6、中和
def episodes(wd, a=None, b=None):
    pw = wd.shift(1); idx = wd.index; eps = []; st = None
    for i, d in enumerate(idx):
        o = (pw.iloc[i] < 1) if i > 0 else False
        if o and st is None: st = d
        if (not o) and st is not None: eps.append((st, idx[i - 1])); st = None
    if st is not None: eps.append((st, idx[-1]))
    if a:
        eps = [(max(s, pd.Timestamp(a)), min(x, pd.Timestamp(b))) for s, x in eps if x >= pd.Timestamp(a) and s <= pd.Timestamp(b)]
    return eps


def contrib(nav, eps):
    rs = nav.pct_change(); re = e50nav.pct_change()
    return [(s, x, float(np.log1p(rs[s:x]).sum() - np.log1p(re[s:x]).sum()), float(np.expm1(np.log1p(re[s:x]).sum()))) for s, x in eps]


def neutral(nav, drop):
    rs = nav.pct_change().copy(); re = e50nav.pct_change()
    for s, x in drop: rs[s:x] = re[s:x]
    rs.iloc[0] = 0
    return nav.iloc[0] * (1 + rs).cumprod()


g = navs['GAPUP']; gw = navs['GAPUP__w']
ev_eps = contrib(g, episodes(gw, *WIN['valid']))
P('驗證段空手段落（起、迄、對數貢獻、0050 段報酬）：')
for x in ev_eps: P('  ', x[0].date(), x[1].date(), f'{x[2]:+.4f}', f'{x[3]*100:+.2f}%')
P(f'  合計 {sum(x[2] for x in ev_eps):+.4f}；正貢獻合計 {sum(x[2] for x in ev_eps if x[2] > 0):+.4f}')
order = sorted(ev_eps, key=lambda x: -x[2])
for k in (1, 2, 3):
    nn = neutral(g, [(x[0], x[1]) for x in order[:k] if x[2] > 0])
    s = stats(nn, 'valid'); P(f'  中和驗證前 {k} 段：年化 {s["CAGR"]*100:.2f} Sh {s["Sharpe"]:.3f} MDD {s["MDD"]*100:.2f}')
    if k == 1: K['K6'] = s['Sharpe'] > ev['Sharpe']
fe = contrib(g, episodes(gw)); of = sorted(fe, key=lambda x: -x[2])
for k in (1, 2, 3):
    nn = neutral(g, [(x[0], x[1]) for x in of[:k] if x[2] > 0])
    st_ = {w: stats(nn, w) for w in WIN}
    P(f'  中和全期前 {k} 段 {[(str(x[0].date()), str(x[1].date())) for x in of[:k]]}: 訓練 Sh {st_["train"]["Sharpe"]:.3f} 全期 年化 {st_["full"]["CAGR"]*100:.2f} Sh {st_["full"]["Sharpe"]:.3f} MDD {st_["full"]["MDD"]*100:.2f}')
P('判定（自算）', K)

# ---------------- 七段空頭、逐年
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
def bear(nav, a, b):
    pre = nav[nav.index < a]; s = pd.concat([pre.iloc[-1:], nav[(nav.index >= a) & (nav.index <= b)]])
    return s.iloc[-1] / s.iloc[0] - 1, (s / s.cummax() - 1).min()
for k_, (a, b) in BEARS.items():
    P('空頭', k_, *[f'{c}: {bear(navs[c], a, b)[0]*100:+.2f}%/{bear(navs[c], a, b)[1]*100:.2f}%' for c in ['GAPUP', 'GAPUP__x2', 'E50', 'GAP0', 'D1_MA200']])
def yearly(nav):
    ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; o = {}
    for y, v in ye.items(): o[y] = v / prev - 1; prev = v
    return o
yg, ye_ = yearly(g), yearly(e50nav)
P('逐年 GAPUP/0050：' + '  '.join(f'{y} {yg[y]*100:+.2f}/{ye_[y]*100:+.2f}({(yg[y]-ye_[y])*100:+.1f})' for y in yg))
P(f'2008～2025 贏 0050 年數：{sum(yg[y] > ye_[y] for y in range(2008, 2026))}')
# 2026 落後拆解：2026 年內每個空手段 0050 報酬
for s, x, c, r0 in fe:
    if x >= pd.Timestamp('2025-11-01'):
        s2 = max(s, pd.Timestamp('2026-01-01'))
        if s2 <= x:
            rr = e50nav[e50nav.index < s2].iloc[-1]
            P(f'  2026 年內空手 {s2.date()}～{x.date()}：0050 {(e50nav[x]/rr-1)*100:+.2f}%（整段 {s.date()}～{x.date()} 0050 {r0*100:+.2f}%）')

# ---------------- 交易統計
w_ = navs['GAPUP__w']
def inwin(i, w): a, b = WIN[w]; return (i >= pd.Timestamp(a)) & (i <= pd.Timestamp(b))
for w in WIN:
    msk = inwin(w_.index, w)
    nsw = sum(1 for d, *_ in navs['GAPUP__trades'] if inwin(pd.DatetimeIndex([d]), w)[0] and d != IDX[t0])
    P(f'GAPUP {w}: 切換 {nsw} 平均0050權重 {w_[msk].mean():.4f} 空手天數比例 {(w_[msk] < 1).mean():.4f}')
P(f'GAPUP 成本合計 {navs["GAPUP__cost"]:.0f}')

# ---------------- 安慰劑
tl = sorted(tg['GAPUP']); wl = [tg['GAPUP'][t] for t in tl]
pv, pt = [], []
for sh in range(1, len(wl)):
    ov = {tl[i]: wl[(i - sh) % len(wl)] for i in range(len(wl))}
    nv, *_ = run(ov, 1.0)
    pv.append(stats(nv, 'valid', ())['Sharpe']); pt.append(stats(nv, 'train', ())['Sharpe'])
pv, pt = np.array(pv), np.array(pt)
P(f'安慰劑 {len(pv)} 次：驗證勝過 {(pv < gv["Sharpe"]).mean()*100:.1f}%（{(pv < gv["Sharpe"]).sum()}）中位 {np.median(pv):.3f}；訓練勝過 {(pt < tab["GAPUP"]["train"]["Sharpe"]).mean()*100:.1f}% 中位 {np.median(pt):.3f}')

# ---------------- SURGE 相關、50/50
sg = pd.read_csv(RS / 'agents/long_base_v3/base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC'].reindex(IDX[t0:])
rs = g.pct_change(); rg = sg.pct_change(fill_method=None); re = e50nav.pct_change()
for w in WIN:
    msk = inwin(rs.index, w)
    P(f'相關 {w}: SURGE {rs[msk].corr(rg[msk]):.3f}  0050 {rs[msk].corr(re[msk]):.3f}')
mix = 1e7 * (1 + 0.5 * rs.fillna(0) + 0.5 * rg.fillna(0)).cumprod()
for w in WIN:
    a = stats(mix, w, ()); b_ = stats(sg.dropna(), w, ())
    P(f'50/50 {w}: {a["CAGR"]*100:.2f}/{a["MDD"]*100:.2f}/{a["Sharpe"]:.3f}  SURGE {b_["CAGR"]*100:.2f}/{b_["MDD"]*100:.2f}/{b_["Sharpe"]:.3f}')

# ---------------- 訊號邊際（PIT 修正值風險）
rows = []
prev = None
for t in ex:
    L = mon[t] - 2; mg = GAP[L] - GAP[L - 3]; s = int(mg > 0)
    mge = GAPE[L] - GAPE[L - 3]
    rows.append(dict(exec_date=str(IDX[t].date()), data_month=str(L), gap_L=round(GAP[L], 4), gap_Lm3=round(GAP[L - 3], 4), margin=round(mg, 4),
                     signal=s, switch=int(prev is not None and s != prev), eop_margin=round(mge, 4), eop_signal=int(mge > 0),
                     period='valid' if IDX[t] >= pd.Timestamp('2019-04-01') else ('train' if IDX[t] > IDX[t0] else 't0')))
    prev = s
mg_df = pd.DataFrame(rows); mg_df.to_csv(OUT / 'gapup_margins.csv', index=False)
vv = mg_df[mg_df.period == 'valid']
P(f'驗證段執行日 {len(vv)}；切換 {vv.switch.sum()}；|邊際|<0.5 的切換 {((vv.switch == 1) & (vv.margin.abs() < 0.5)).sum()}；|邊際|<0.5 的全部執行日 {(vv.margin.abs() < 0.5).sum()}；<0.2 {(vv.margin.abs() < 0.2).sum()}；<0.1 {(vv.margin.abs() < 0.1).sum()}')
P('驗證段切換清單（邊際）：')
for _, r_ in vv[vv.switch == 1].iterrows():
    P(f'  {r_.exec_date} → {"0050" if r_.signal else "定存"} 資料月 {r_.data_month} gap {r_.gap_L:+.2f} vs {r_.gap_Lm3:+.2f} 邊際 {r_.margin:+.3f} 期底邊際 {r_.eop_margin:+.3f}')
P('驗證段非切換但 |邊際|<0.5 的執行日：')
for _, r_ in vv[(vv.switch == 0) & (vv.margin.abs() < 0.5)].iterrows():
    P(f'  {r_.exec_date} 維持 {"0050" if r_.signal else "定存"} 邊際 {r_.margin:+.3f}')

# 逐一翻轉：每個驗證段 |邊際|<0.5 的執行日單獨翻轉該月訊號（其餘不變），看 K1～K4
flip_rows = []
for _, r_ in vv[vv.margin.abs() < 0.5].iterrows():
    t = int(IDX.get_loc(pd.Timestamp(r_.exec_date)))
    ov = dict(tg['GAPUP']); ov[t] = 1 - ov[t]
    for k, lab in [(1.0, 's'), (2.0, 'x2')]:
        nv, *_ = run(ov, k); st_ = stats(nv, 'valid', (4548,))
        if lab == 's': s1 = st_
        else: s2 = st_
    k123 = lambda s: (s['Sharpe'] > ev['Sharpe'], s['MDD'] >= ev['MDD'] + 0.1, s['CAGR'] >= ev['CAGR'] - 0.05)
    flip_rows.append(dict(exec_date=r_.exec_date, margin=r_.margin, valid_CAGR=s1['CAGR'], valid_Sharpe=s1['Sharpe'], valid_MDD=s1['MDD'], DSR=s1['DSR_4548'],
                          K1K2K3=''.join('1' if x else '0' for x in k123(s1)), K4=all(k123(s2))))
fr = pd.DataFrame(flip_rows); fr.to_csv(OUT / 'flip_one_at_a_time.csv', index=False)
P('單月翻轉（驗證段 |邊際|<0.5）：'); P(fr.round(4).to_string(index=False))

# 隨機修正擾動：每個資料月 gap 加 N(0,σ)（σ＝修正幅度假設），重算訊號與淨值
rng = np.random.default_rng(41)
noise_rows = []
months = GAP.index
for sig_ in (0.05, 0.1, 0.2, 0.3, 0.5):
    res = []
    for it in range(200):
        gp = GAP + pd.Series(rng.normal(0, sig_, len(months)), index=months)
        ov = {int(t): sig_gapup(t, gp) for t in ex}
        nv, *_ = run(ov, 1.0); nx, *_ = run(ov, 2.0)
        s1 = stats(nv, 'valid', (4548,)); s2 = stats(nx, 'valid', ())
        k123 = lambda s: s['Sharpe'] > ev['Sharpe'] and s['MDD'] >= ev['MDD'] + 0.1 and s['CAGR'] >= ev['CAGR'] - 0.05
        nflip = sum(ov[t] != tg['GAPUP'][t] for t in ex if IDX[t] >= pd.Timestamp('2019-04-01'))
        res.append((s1['CAGR'], s1['Sharpe'], s1['MDD'], s1['DSR_4548'], k123(s1) and k123(s2), nflip))
    a = np.array(res, dtype=float)
    noise_rows.append(dict(sigma_pp=sig_, n=200, med_valid_CAGR=np.median(a[:, 0]), p10_valid_CAGR=np.quantile(a[:, 0], .1), med_valid_Sharpe=np.median(a[:, 1]),
                           p10_valid_Sharpe=np.quantile(a[:, 1], .1), med_valid_MDD=np.median(a[:, 2]), p10_valid_MDD=np.quantile(a[:, 2], .1),
                           frac_K1toK4_pass=a[:, 4].mean(), med_flipped_valid_months=np.median(a[:, 5]), max_DSR=a[:, 3].max()))
nz = pd.DataFrame(noise_rows); nz.to_csv(OUT / 'revision_noise_sim.csv', index=False)
P('修正值擾動模擬：'); P(nz.round(4).to_string(index=False))

(OUT / 'mon41_rebuild_out.txt').write_text('\n'.join(lines) + '\n')
