#!/usr/bin/env python3
"""REP-S156 步驟 1：獨立重算 S156 的主要數字。只依 S156 的 SPEC.txt／FINDINGS.md 文字與既有資料，
沒有讀 S156 的任何 .py，也沒有呼叫 s71lib／s17lib／cslib 的 SURGE、訊號日函式（分數、訊號日、遮罩、股池全部在本檔重寫）。
輸入：r0_dump_panel.py 倒出的面板陣列（含息日報酬 R、成交值均量 V60、收盤 C、市場別 MK、創新板、0050 含息序列）、
      S154 營收合併檔、期限例外表、S75 v3 淨值與交易檔、S154 延伸淨值。
python3 -I -B r1_main.py → rep_monthly.csv、rep_results.json"""
import json, math
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent; RS = AG.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
z = np.load(TMP / 'rep156' / 'dump.npz')
IDX = pd.DatetimeIndex(z['IDX']); COLS = z['COLS'].astype(str); T, N = len(IDX), len(COLS)
R = np.nan_to_num(z['R'], nan=0.0); C = z['C']; MK = z['MK']; V60 = z['V60']; AMT = z['AMT']; E50 = z['E50']; INNOV = z['INNOV']
MA60ok = z['F_MA60']; RET20 = z['RET20']; Oraw = z['O']; G = z['G']
OUT = {}

# ---------------- 股池（自己照文字重寫）：上市、非創新板、60 日均成交值 ≥ 1,000 萬、收盤 ≥ 10、當日有成交、非 91 開頭
traded = np.isfinite(C) & (np.nan_to_num(AMT) > 0)
not91 = np.array([not c.startswith('91') for c in COLS])
U = (MK == 1) & ~INNOV & (V60 >= 1e7) & (C >= 10) & traded & not91[None, :]
OUT['universe_vs_engine'] = dict(cells_mine=int(U.sum()), cells_engine=int(z['U'].sum()), differ=int((U != z['U']).sum()))
has_px = np.isfinite(C)
last_px = np.array([IDX[np.flatnonzero(has_px[:, j])[-1]] if has_px[:, j].any() else pd.NaT for j in range(N)])
ALIVE = np.array([(d is not pd.NaT) and (pd.Timestamp(d) >= pd.Timestamp('2026-10-01')) for d in last_px])   # 口徑 B（只用本面板的價格判定）
OUT['alive'] = dict(n_cols=N, alive=int(ALIVE.sum()), later_delisted=int((~ALIVE).sum()))

# ---------------- 營收 → 分數 Z（自己重寫；B2 的校正照 s71lib 檔頭與 rev_rule 說明文字的定義）
rv = pd.read_csv(TMP / 's154' / 'cache_ext' / 'tw_revenue_ext.csv', dtype={'code': str})
rv['m'] = pd.PeriodIndex(rv['month'].str[:7], freq='M'); rv['x'] = pd.to_numeric(rv['revenue_k_twd'], errors='coerce')
rv['pri'] = (rv['market'] != 'sii').astype(int)
rv = rv.sort_values(['m', 'code', 'pri']).drop_duplicates(['m', 'code'], keep='first')
REVALL = rv                                                        # 全部代號（缺口檢查用）
W = rv.pivot(index='m', columns='code', values='x')
W = W.reindex(pd.period_range(W.index.min(), W.index.max(), freq='M')).reindex(columns=COLS); W = W.where(W > 0)
MONTHS = W.index; Mi = {m: i for i, m in enumerate(MONTHS)}

def zs(D):
    """Z＝(D − 前 24 個月平均) ÷ 前 24 個月樣本標準差；24 個月都要有值；標準差 ≈ 0 當缺值。直接迴圈，不用既有函式。"""
    A = D.to_numpy(float); out = np.full(A.shape, np.nan)
    for i in range(24, A.shape[0]):
        w = A[i - 24:i]; ok = np.isfinite(w).all(axis=0) & np.isfinite(A[i])
        if not ok.any(): continue
        ww = w[:, ok]; mu = ww.mean(axis=0); sd = ww.std(axis=0, ddof=1); sc = np.abs(ww).mean(axis=0)
        good = sd > 1e-9 * (sc + 1e-12)
        v = np.full(ok.sum(), np.nan); v[good] = (A[i, ok][good] - mu[good]) / sd[good]; out[i, ok] = v
    return pd.DataFrame(out, index=D.index, columns=D.columns)

Dm = W - W.shift(12); Dm.loc[Dm.index.year == 2013] = np.nan
Z_MASK = zs(Dm)
def kn(n):
    """k_n＝max(1, exp(a))，a＝2013 年前 n 月合計對 2012 年末 n 月合計的對數跳動 − 2008～2012 同一跳動的中位數（至少 3 年有值）。"""
    def jump(y):
        a = W.loc[pd.Period(f'{y}-01'):pd.Period(f'{y}-{n:02d}')]; b = W.loc[pd.Period(f'{y-1}-{13-n:02d}'):pd.Period(f'{y-1}-12')]
        return np.log(a.sum(min_count=n) / b.sum(min_count=n))
    pri = pd.concat([jump(y) for y in (2008, 2009, 2010, 2011, 2012)], axis=1)
    a = jump(2013) - pri.median(axis=1); a[pri.notna().sum(axis=1) < 3] = np.nan
    return np.exp(a.clip(lower=0))
Z_B2 = Z_MASK.copy()
for n in (1, 2, 3):
    k = kn(n).reindex(COLS).to_numpy(float)
    Wa = W.copy(); pre = np.asarray(W.index < pd.Period('2013-01')); Wa.iloc[pre] = W.iloc[pre].to_numpy() * np.where(np.isfinite(k), k, 1.0)[None, :]
    Db = Wa - Wa.shift(12); Db.loc[Db.index.year == 2013, COLS[~np.isfinite(k)]] = np.nan
    Zn = zs(Db)
    rows = (Z_B2.index == pd.Period(f'2013-{n:02d}')) if n < 3 else (Z_B2.index >= pd.Period('2013-03'))
    Z_B2.loc[rows] = Zn.loc[rows]
for Z_ in (Z_MASK, Z_B2): Z_.loc[Z_.index < pd.Period('2006-01')] = np.nan

# ---------------- 訊號日：次月 10 日（含）以後第一個交易日的下一個交易日；例外表 apply=1 的月份改用延後後的期限
ex = pd.read_csv(RS / 'raw/rev_deadline_exceptions/deadline_exceptions.csv', dtype=str); ex = ex[ex['apply'].str.strip() == '1']
EXC = {pd.Period(r.rev_month, 'M'): pd.Timestamp(r.actual_deadline) for r in ex.itertuples()}
OUT['deadline_exceptions_applied'] = {str(k): str(v.date()) for k, v in EXC.items()}
i15 = pd.read_csv(RS / 'raw/rev_deadline_exceptions/ins15_list.csv', dtype=str).fillna('')
def sigday(m, shift=0):
    d = (m + 1).to_timestamp() + pd.Timedelta(days=9)
    if m in EXC: d = max(d, EXC[m])
    return int(np.searchsorted(IDX.values, np.datetime64(d), side='left')) + 1 + shift
def hidden(m, k):
    o = []
    for r in i15.itertuples():
        if m < pd.Period(r.start_month, 'M') or (r.end_month.strip() and m > pd.Period(r.end_month, 'M')): continue
        kd = int(np.searchsorted(IDX.values, np.datetime64((m + 1).to_timestamp() + pd.Timedelta(days=int(r.deadline_day) - 1)), side='left'))
        if kd > k: o += list(np.flatnonzero(COLS == r.code.strip()))
    return o

def tstat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 else float('nan')
def welch(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float); a = a[np.isfinite(a)]; b = b[np.isfinite(b)]
    return float((a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))
def spearman(a, b):
    return float(np.corrcoef(pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy())[0, 1])

def monthly(Z, shift=0):
    rows = []
    ms = [m for m in MONTHS if m >= pd.Period('2006-01')]
    ks = {m: sigday(m, shift) for m in ms}
    for a, m in enumerate(ms):
        k = ks[m]
        if a + 1 >= len(ms): break
        k2 = ks[ms[a + 1]]
        if k < 61 or k >= T: continue
        zrow = Z.loc[m].to_numpy(float).copy(); h = hidden(m, k)
        if h: zrow[h] = np.nan
        u = U[k]; okA = u & np.isfinite(zrow)
        if okA.sum() < 50: continue
        if k2 >= T: continue                                   # 沒有完整持有期
        r = np.prod(1 + R[k + 1:k2 + 1], axis=0) - 1
        e50 = E50[k2] / E50[k] - 1
        d = dict(rev_month=str(m), sig_date=IDX[k], next_sig=IDX[k2], e50=e50, n_pool=int(u.sum()), pool_all_mean=float(r[u].mean()),
                 pool_all_sd=float(r[u].std(ddof=1)), pool_all_ge30=float((r[u] >= 0.30).mean()))
        for tag, ok in (('A', okA), ('B', okA & ALIVE)):
            zz = zrow[ok]; rr = r[ok]; q2, q8 = np.quantile(zz, 0.2), np.quantile(zz, 0.8); q9 = np.quantile(zz, 0.9)
            top, bot = rr[zz >= q8], rr[zz <= q2]; sd = rr.std(ddof=1)
            d.update({f'n_{tag}': int(ok.sum()), f'F1_{tag}': float(top.mean() - bot.mean()), f'F2_{tag}': spearman(zz, rr), f'F3_{tag}': float(rr[zz >= q9].mean() - rr.mean()),
                      f'F4_{tag}': float((top.mean() - bot.mean()) / sd), f'S3_{tag}': float(sd), f'S4_{tag}': float((rr >= 0.30).mean()),
                      f'top_{tag}': float(top.mean()), f'bot_{tag}': float(bot.mean()), f'pool_{tag}': float(rr.mean())})
        # 條件拆解（口徑 A）
        zA = np.where(okA, zrow, -np.inf)
        order = np.argsort(-zA, kind='stable')
        L1 = [j for j in order[:10] if okA[j]]
        okM = okA & MA60ok[k]; zM = np.where(okM, zrow, -np.inf); oM = np.argsort(-zM, kind='stable'); L2 = [j for j in oM[:10] if okM[j]]
        L3 = [j for j in L2 if RET20[k, j] > 0.10]
        d.update(L1=float(r[L1].mean()), L2=float(r[L2].mean()), L3=(float(r[L3].mean()) if L3 else np.nan), n_L3=len(L3), L2_ge30=float((r[L2] >= 0.30).mean()), L3_codes=' '.join(sorted(COLS[L3])))
        # 缺口上下界：股池內「後來下市、且沒有分數」的公司
        miss = u & ~np.isfinite(zrow) & ~ALIVE
        d['n_miss_delisted'] = int(miss.sum()); d['n_pool_delisted'] = int((u & ~ALIVE).sum()); d['n_A_delisted'] = int((okA & ~ALIVE).sum())
        zz = zrow[okA]; rr = r[okA]; q2, q8 = np.quantile(zz, 0.2), np.quantile(zz, 0.8); top, bot = rr[zz >= q8], rr[zz <= q2]
        if miss.sum():
            rm = r[miss]; d['miss_mean'] = float(rm.mean())
            d['F1_lo'] = float(np.r_[top, rm].mean() - bot.mean()); d['F1_hi'] = float(top.mean() - np.r_[bot, rm].mean())
        else:
            d['miss_mean'] = np.nan; d['F1_lo'] = d['F1_hi'] = float(top.mean() - bot.mean())
        rows.append(d)
    return pd.DataFrame(rows)

SEG = dict(X0=('2006-02', '2007-12'), X1=('2008-01', '2012-12'), X2=('2013-01', '2018-12'), X3=('2019-01', '2099-12'), PRE=('2006-02', '2018-12'), PREp=('2008-01', '2018-12'),
           LATE=('2019-01', '2099-12'), OOS=('2008-01', '2015-06'), IS=('2015-07', '2099-12'), ALL=('2006-02', '2099-12'))
def seg(df, name):
    a, b = SEG[name]; p = df['sig_date'].dt.to_period('M'); return df[(p >= pd.Period(a)) & (p <= pd.Period(b))]
def summ(df, col):
    o = {}
    for s in SEG:
        x = seg(df, s)[col].dropna().to_numpy()
        o[s] = dict(mean=float(x.mean()), t=tstat(x), n=int(len(x)), pos=float((x > 0).mean()))
    for a, b in (('LATE', 'PRE'), ('LATE', 'PREp'), ('IS', 'OOS'), ('X3', 'X2'), ('X2', 'X1')):
        o[f'{a}-{b}'] = dict(diff=o[a]['mean'] - o[b]['mean'], welch_t=welch(seg(df, a)[col], seg(df, b)[col]))
    o['yearly'] = {int(y): float(v) for y, v in df.groupby(df['sig_date'].dt.year)[col].mean().items()}
    return o

RES = {}
for ver, Z in (('B2', Z_B2), ('MASK', Z_MASK)):
    df = monthly(Z); df['LQ5_x50'] = df['top_A'] - df['e50']; df['L3_x50'] = df['L3'] - df['e50']; df['L2_xpool'] = df['L2'] - df['pool_A']; df['RULE_INC'] = df['L3'] - df['top_A']
    df.to_csv(HERE / f'rep_monthly_{ver}.csv', index=False, float_format='%.10g')
    cols = ['F1_A', 'F1_B', 'F2_A', 'F2_B', 'F3_A', 'F4_A', 'F4_B', 'S3_A', 'S3_B', 'S4_A', 'S4_B', 'pool_all_sd', 'pool_all_ge30', 'LQ5_x50', 'L3_x50', 'L2_xpool', 'RULE_INC', 'F1_lo', 'F1_hi', 'L2_ge30']
    RES[ver] = dict(n_months=int(len(df)), first_sig=str(df['sig_date'].iloc[0].date()), last_sig=str(df['sig_date'].iloc[-1].date()), mean_n_A=float(df['n_A'].mean()), mean_n_B=float(df['n_B'].mean()),
                    **{c: summ(df, c) for c in cols})
    for s in ('PRE', 'LATE', 'X2', 'X3'):
        x = seg(df, s); RES[ver][f'S4_ratio_note_{s}'] = None
    for c in ('S3_A', 'S4_A', 'S3_B', 'S4_B', 'pool_all_sd', 'pool_all_ge30'):
        RES[ver][c]['ratio_LATE_PRE'] = RES[ver][c]['LATE']['mean'] / RES[ver][c]['PRE']['mean']; RES[ver][c]['ratio_LATE_PREp'] = RES[ver][c]['LATE']['mean'] / RES[ver][c]['PREp']['mean']
    # 36 個月滾動 F1 t 的最小值
    f = df['F1_A'].to_numpy(); tt = [tstat(f[i - 36:i]) for i in range(36, len(f) + 1)]
    RES[ver]['roll36_F1_t_min'] = float(min(tt))
    # 可量的覆蓋差（2006-02～2010-12）：口徑 B − A
    x = df[(df['sig_date'] >= '2006-02-01') & (df['sig_date'] <= '2010-12-31')]; dd = (x['F1_B'] - x['F1_A']).to_numpy()
    RES[ver]['d_cov_F1_2006_2010'] = dict(n=int(len(x)), mean=float(dd.mean()), paired_t=tstat(dd))
    RES[ver]['miss_delisted_by_year'] = {int(y): dict(n_miss=float(g['n_miss_delisted'].mean()), n_pool_del=float(g['n_pool_delisted'].mean()), n_A_del=float(g['n_A_delisted'].mean()), n_pool=float(g['n_pool'].mean()),
                                                      miss_minus_poolA=float((g['miss_mean'] - g['pool_A']).mean())) for y, g in df.groupby(df['sig_date'].dt.year)}
    if ver == 'B2': DF = df
# 公告日敏感度（事後、描述性）：訊號日往後移 2、5 個交易日
for sh in (2, 5):
    d2 = monthly(Z_B2, sh); RES[f'B2_shift+{sh}'] = dict(n_months=int(len(d2)), F1_A=summ(d2, 'F1_A'), F2_A=summ(d2, 'F2_A'))
OUT['factor'] = RES

# ---------------- 帳戶層與集中度（S75 v3 V_BRIDGE）
V3 = AG / 's75_continuous_2008_2026/v3_2026-11-25_limit7'
nav = pd.read_csv(V3 / 'nav_2008_2026_v3.csv.gz', parse_dates=['date']).set_index('date')
tr = pd.read_csv(V3 / 'trades_v3.csv.gz', dtype={'code': str}, parse_dates=['sig_date', 'ent_date', 'exit_date']); tr = tr[tr['version'] == 'V_BRIDGE'].reset_index(drop=True)
def mexc(s, b, a='2019-01', e='2026-10'):
    def mr(x):
        g = x.groupby(x.index.to_period('M')).last(); return g.pct_change().dropna()
    d = (mr(s) - mr(b)); d = d[(d.index >= pd.Period(a)) & (d.index <= pd.Period(e))]
    return d
def acct(s, b, a='2019-01', e='2026-10'):
    d = mexc(s, b, a, e); return dict(ann_excess=float(d.mean() * 12), t=tstat(d.to_numpy()), n=int(len(d)))
ACC = {}
for nm, (a, e) in dict(OOS=('2008-02', '2015-06'), IS=('2015-07', '2026-10'), IS1=('2015-07', '2018-12'), LATE=('2019-01', '2026-10'), FULL=('2008-02', '2026-10')).items():
    ACC[nm] = dict(V_BRIDGE=acct(nav['V_BRIDGE'], nav['0050'], a, e), V_MASK=acct(nav['V_MASK'], nav['0050'], a, e))
def cagr(s, d0):
    s = s.loc[d0:]; return float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1)
D0 = nav.index[nav.index < '2019-01-01'][-1]
ACC['cagr_from_2018_end'] = dict(base=str(D0.date()), V_BRIDGE=cagr(nav['V_BRIDGE'], D0), e0050=cagr(nav['0050'], D0))
pos = {d: i for i, d in enumerate(IDX)}; cj = {c: j for j, c in enumerate(COLS)}
def trade_path(r):
    """逐日（面板列）V − W 的變動；回傳 Series（index＝日期）。"""
    j = cj[r.code]; te = pos[r.ent_date]; tx = pos[r.exit_date] if pd.notna(r.exit_date) and r.exit_date in pos else T - 1
    rows = np.arange(te - 1, tx + 1); V = np.empty(len(rows)); Wv = np.empty(len(rows))
    V[0] = r.cost; V[1] = r.cost * C[te, j] / Oraw[te, j]
    for a in range(2, len(rows)): V[a] = V[1] * G[rows[a], j] / G[te, j]
    if r.why != 'open_end': V[-1] = r.proceeds
    Wv[:] = r.cost * E50[rows] / E50[te - 1]
    return pd.Series(np.diff(V - Wv), index=IDX[rows[1:]])
late = tr[tr['ent_date'] >= '2019-01-01'].sort_values('pnl', ascending=False)
ACC['n_trades_late'] = int(len(late)); ACC['why_counts_late'] = late['why'].value_counts().to_dict()
ACC['top10'] = [dict(code=r.code, ent=str(r.ent_date.date()), exit=str(r.exit_date.date()) if pd.notna(r.exit_date) else None, ret=float(r.ret), pnl=float(r.pnl), why=r.why) for r in late.head(10).itertuples()]
rd = nav['V_BRIDGE'].pct_change().fillna(0.0)
for nk in (5, 10):
    adj = pd.Series(0.0, index=nav.index)
    for r in late.head(nk).itertuples():
        p = trade_path(r); adj = adj.add(p.reindex(nav.index).fillna(0.0), fill_value=0.0)
    r2 = rd - adj / nav['V_BRIDGE'].shift(1).fillna(nav['V_BRIDGE'].iloc[0])
    n2 = (1 + r2).cumprod() * nav['V_BRIDGE'].iloc[0]
    ACC[f'ex_top{nk}'] = dict(**acct(n2, nav['0050']), cagr=cagr(n2, D0))
    # 另一口徑（較粗）：不逐日，直接把每筆的總超額損益在出場月扣掉 —— 不做，僅保留逐日法
d = mexc(nav['V_BRIDGE'], nav['0050']); dx = d[~d.index.year.isin([2020, 2021])]
ACC['ex_2020_2021'] = dict(ann_excess=float(dx.mean() * 12), t=tstat(dx.to_numpy()), n=int(len(dx)))
OUT['account'] = ACC

# ---------------- 資料缺口檢查 1：營收檔與後來下市公司
RA = REVALL[REVALL['x'] > 0]
lastrev = RA.groupby('code')['m'].max(); endm = RA['m'].max()
stopped = lastrev[lastrev < pd.Period('2026-06')]
GAP = dict(rev_last_month=str(endm), n_codes=int(lastrev.size), stopped_by_year={int(y): int(n) for y, n in stopped.groupby(stopped.map(lambda p: p.year)).size().items()})
rev_by_year = {y: set(RA.loc[RA['m'].map(lambda p: p.year) == y, 'code']) for y in range(2006, 2027)}
tab = {}
yr = IDX.year.to_numpy()
for y in range(2006, 2027):
    hp = (has_px & (MK == 1))[yr == y].any(axis=0)
    dl = hp & ~ALIVE; al = hp & ALIVE
    inrev = np.array([c in rev_by_year[y] for c in COLS])
    tab[y] = dict(listed_with_price=int(hp.sum()), later_delisted=int(dl.sum()), later_delisted_with_rev=int((dl & inrev).sum()), alive=int(al.sum()), alive_with_rev=int((al & inrev).sum()))
GAP['twse_by_year'] = tab
lastpx_year = pd.Series([pd.Timestamp(d).year for d, a in zip(last_px, ALIVE) if not a]).value_counts().sort_index()
GAP['last_price_year_of_delisted'] = {int(k): int(v) for k, v in lastpx_year.items()}
GAP['revenue_columns'] = list(pd.read_csv(TMP / 's154' / 'cache_ext' / 'tw_revenue_ext.csv', nrows=1).columns)
OUT['gap'] = GAP
json.dump(OUT, open(HERE / 'rep_results.json', 'w'), ensure_ascii=False, indent=1, default=str)

# ---------------- 列印
f = RES['B2']; p = lambda v: f'{v*100:.2f}'
print('universe', OUT['universe_vs_engine'], OUT['alive'], 'months', f['n_months'], f['first_sig'], f['last_sig'], 'nA', round(f['mean_n_A']), 'nB', round(f['mean_n_B']))
for c in ('F1_A', 'F1_B', 'F2_A', 'F2_B', 'F4_A', 'F4_B', 'S3_A', 'S4_A', 'S4_B', 'pool_all_sd', 'pool_all_ge30', 'LQ5_x50', 'L3_x50', 'L2_xpool', 'RULE_INC', 'F1_lo', 'F1_hi'):
    s = f[c]; print(c, ' '.join(f"{k}={p(s[k]['mean'])}({s[k]['t']:.2f})[{s[k]['n']}]" for k in ('X0', 'X1', 'X2', 'X3', 'PRE', 'PREp', 'LATE', 'OOS', 'IS')), '| L-P', p(s['LATE-PRE']['diff']), f"{s['LATE-PRE']['welch_t']:.2f}", '| L-Pp', f"{s['LATE-PREp']['welch_t']:.2f}", '| IS-OOS', f"{s['IS-OOS']['welch_t']:.2f}", s.get('ratio_LATE_PRE'), s.get('ratio_LATE_PREp'))
print('F1 yearly', {y: round(v * 100, 2) for y, v in f['F1_A']['yearly'].items()}); print('roll36 min t', f['roll36_F1_t_min'], 'd_cov', f['d_cov_F1_2006_2010'])
print('MASK', {c: (p(RES['MASK'][c]['PRE']['mean']), p(RES['MASK'][c]['LATE']['mean']), round(RES['MASK'][c]['LATE-PRE']['welch_t'], 2)) for c in ('F1_A', 'F2_A', 'F4_A')}, RES['MASK']['n_months'])
for sh in (2, 5):
    g = RES[f'B2_shift+{sh}']; print('shift', sh, {c: (p(g[c]['PRE']['mean']), p(g[c]['LATE']['mean']), round(g[c]['LATE-PRE']['welch_t'], 2)) for c in ('F1_A', 'F2_A')})
print(json.dumps(ACC, ensure_ascii=False, indent=0, default=str)); print(json.dumps(GAP, ensure_ascii=False, default=str)); print(f['miss_delisted_by_year'])
