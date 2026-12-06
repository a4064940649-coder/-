# -*- coding: utf-8 -*-
"""MON-40 獨立重算 NEW-05（不 import 研究員 talib／run；只依 PREREG 文字自寫）。
用法：python3 -I -B mon40_recompute.py
輸入：研究員事前定版的事件檔 phase1_cases.csv、phase1_followups.csv（CODE.sha256 內，正式執行直接讀）；價格與 0050／利率直接讀原始檔。
做：
  1) 依 PREREG 規則（日報酬＝收盤÷參考價−1 等）重算 A_T20 嚴成本、成本×2、零成本，及 A_XC、A_T40、C_XE、L_XC、A_XE 嚴成本，逐日淨值、交易對正式檔。
  2) 敏感度（不改判定）：(S1) 前一日無成交時以「前一成交收盤」估值（修正上櫃無成交日參考價漂移、asoul 無收盤後 X 日記 0）；
     (S2) 補上漏收的環電 2350 2009-11-19 案；(S3) L_XC 改用「可得日前」20 日均成交值。
輸出：recompute_summary.txt、recompute_nav.csv、recompute_trades_A_T20.csv、sens_summary.txt
"""
import glob, math, sys, json
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
N5 = RS / 'agents/new05'
OUT = RS / 'agents/data_monitor/mon40'
E50F = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
E50O = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont/e50_ohlc.csv')
RATEF = RAW / 'ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'
END = pd.Timestamp('2026-10-22')

# ---------------- 交易日曆
cal = pd.read_csv(E50F, parse_dates=['date'])
IDX = pd.DatetimeIndex(sorted(cal.date[(cal.date >= '2007-01-02') & (cal.date <= END)]))
FULLCAL = '--fullcal' in sys.argv
if FULLCAL:   # 敏感度 S4：補回 e50 日曆缺的市場交易日（mon40_calendar.py：2025-06-11～06-17 共 5 日，0050 分割停止買賣）
    mk = []
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'close']); d = d[d.close.notna()]
        g = d.groupby('date').size(); mk += [pd.Timestamp(str(k)) for k, v in g.items() if v >= 300]
    IDX = IDX.union(pd.DatetimeIndex([x for x in mk if x <= END]))
T = len(IDX); pos_of = {d: i for i, d in enumerate(IDX)}

# ---------------- 事件
CS = pd.read_csv(N5 / 'phase1_cases.csv', dtype=str)
FU = pd.read_csv(N5 / 'phase1_followups.csv', dtype=str)
FU['cats'] = FU.cats.fillna('')

def first_cat(cid, cat):
    x = FU[(FU.case_id == cid) & FU.cats.str.split('|').apply(lambda L: cat in L)]
    return x.avail_date.min() if len(x) else None

def tix(d):
    if d is None or (isinstance(d, float) and np.isnan(d)) or d == '':
        return -1
    k = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(d)), side='left'))
    return k if k < T else -1

def load_prices(codes):
    rows = []
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change', 'amount'])
        d = d[d.code.isin(codes) & d.market.isin(['twse', 'tpex'])]
        if len(d):
            rows.append(d.assign(src=0))
    for f in sorted(glob.glob(str(RAW / 'ext_tpex_hist/tables/daily/*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change', 'amount'])
        d = d[d.code.isin(codes) & (d.market == 'tpex')]
        if len(d):
            rows.append(d.assign(src=1))
    a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close', 'change', 'amount'])
    rows.append(a[a.code.isin(codes)].assign(market='twse', src=2))
    P = pd.concat(rows, ignore_index=True)
    P['date'] = pd.to_datetime(P.date.astype(str)); P['code'] = P.code.astype(str)
    P = P[~((P.src >= 1) & (P.date >= '2015-01-01'))]
    P = P.sort_values(['code', 'date', 'src']).drop_duplicates(['code', 'date'])
    P['ref'] = P.close - P.change
    dp = RS / 'data_panel/panel'
    cr = pd.read_parquet(dp / 'close_raw.parquet'); op = pd.read_parquet(dp / 'open.parquet')
    vl = pd.read_parquet(dp / 'value.parquet'); rt = pd.read_parquet(dp / 'ret.parquet')
    have = set(zip(P.code, P.date)); add = []
    for c in sorted(set(codes) & set(cr.columns)):
        s = cr[c].dropna(); s = s[(s.index >= '2007-01-01') & (s.index < '2015-01-01')]
        for d, v in s.items():
            if (c, d) in have:
                continue
            r = rt[c].get(d, np.nan)
            add.append(dict(date=d, code=c, market='twse', open=op[c].get(d, np.nan), close=v, change=np.nan,
                            amount=vl[c].get(d, np.nan), src=3, ref=v / (1 + r) if np.isfinite(r) and r > -0.99 else np.nan))
    if add:
        P = pd.concat([P, pd.DataFrame(add)], ignore_index=True)
    return P

def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)

def lim(ref, pct):
    u = ref * (1 + pct); tu = tick(u); u = np.floor(u / tu + 1e-9) * tu
    d = ref * (1 - pct); td = tick(d); d = np.ceil(d / td - 1e-9) * td
    return u, d

codes = sorted(set(CS.stock_id) | {'2350'})
P = load_prices(set(codes))
P = P[P.date.isin(pos_of)]
COLS = sorted(set(P.code)); N = len(COLS); cj = {c: j for j, c in enumerate(COLS)}
O = np.full((T, N), np.nan); C = np.full((T, N), np.nan); RF = np.full((T, N), np.nan); A = np.full((T, N), np.nan); ROW = np.zeros((T, N), bool)
ti = P.date.map(pos_of).to_numpy(); tj = P.code.map(cj).to_numpy()
O[ti, tj] = P.open.astype(float); C[ti, tj] = P.close.astype(float); RF[ti, tj] = P.ref.astype(float); A[ti, tj] = P.amount.astype(float); ROW[ti, tj] = True
O[~(O > 0)] = np.nan; C[~(C > 0)] = np.nan
LISTED = np.zeros((T, N), bool)
for j in range(N):
    r = np.flatnonzero(ROW[:, j])
    if len(r):
        LISTED[r[0]:r[-1] + 1, j] = True
HAS = np.isfinite(C)
CFF = pd.DataFrame(C).ffill().to_numpy()
PREV = np.vstack([np.full((1, N), np.nan), CFF[:-1]])
REFo = np.where(np.isfinite(RF) & (RF > 0), RF, PREV)          # 官方參考價（缺者前收）
with np.errstate(all='ignore'):
    Rr = np.where(HAS, C / REFo - 1, 0.0)
    bad = (~np.isfinite(Rr) | (np.abs(Rr) > 0.5)) & HAS
    Rr = np.where(bad, C / PREV - 1, Rr)
Rr = np.where(np.isfinite(Rr), Rr, 0.0)
REFv = np.where(np.isfinite(REFo), REFo, PREV)
print('參考價異常改用前收格數', int(bad.sum()))
cut = int(np.searchsorted(IDX.values, np.datetime64('2015-06-01')))
LU = np.full((T, N), np.nan); LD = np.full((T, N), np.nan)
LU[:cut], LD[:cut] = lim(REFv[:cut], 0.07); LU[cut:], LD[cut:] = lim(REFv[cut:], 0.10)
# 敏感度 S1：前一交易日無成交 → 估值參考用前一成交收盤
HASPREV = np.vstack([np.zeros((1, N), bool), HAS[:-1]])
REF_S1 = np.where(HASPREV, REFv, PREV)
with np.errstate(all='ignore'):
    R_S1 = np.where(HAS, C / REF_S1 - 1, 0.0)
    b1 = (~np.isfinite(R_S1) | (np.abs(R_S1) > 0.5)) & HAS
    R_S1 = np.where(b1, C / PREV - 1, R_S1)
R_S1 = np.where(np.isfinite(R_S1), R_S1, 0.0)
REF_S1 = np.where(np.isfinite(REF_S1), REF_S1, PREV)

# 0050、利率
e = pd.read_csv(E50F, parse_dates=['date']).set_index('date')['adj'].sort_index()
E50C = e.reindex(IDX.union(e.index)).ffill().reindex(IDX).to_numpy()
eo = pd.read_csv(E50O, parse_dates=['date']).set_index('date').reindex(IDX)
ratio = (eo.open / eo.close).to_numpy(); E50O_raw = eo.open.to_numpy()
E50Op = np.where(np.isfinite(ratio), E50C * ratio, np.r_[np.nan, E50C[:-1]])
ra = pd.read_csv(RATEF); ra = ra[ra['銀行'] == '第一銀行'][['年月', '定存利率-一年期-機動']].dropna()
rp = pd.Series(ra['定存利率-一年期-機動'].astype(float).to_numpy(), index=pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in ra['年月']])).sort_index()
mp = pd.PeriodIndex(IDX, freq='M')
RATE = (1 + rp.reindex(rp.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100) ** (1 / 245) - 1
t0 = int(np.searchsorted(IDX.values, np.datetime64('2007-12-31')))
odd_t = int(np.searchsorted(IDX.values, np.datetime64('2020-10-26')))
AMT20 = pd.DataFrame(np.nan_to_num(A, nan=0.0)).rolling(20, min_periods=1).mean().to_numpy()

# ---------------- 案表
def case_table(extra=None, tv_fix=False):
    rows = []
    src = CS.copy()
    if extra is not None:
        src = pd.concat([src, extra], ignore_index=True)
    for r in src.itertuples():
        if r.stock_id not in cj:
            continue
        tv = float(r.tv20_pre) if isinstance(r.tv20_pre, str) and r.tv20_pre not in ('', 'nan') else np.nan
        tev = tix(r.ev_avail)
        if tv_fix:   # 可得日前 20 個有列交易日的均成交值（無成交記 0）
            j = cj[r.stock_id]; rr = np.flatnonzero(ROW[:tev, j])[-20:]
            tv = float(np.nan_to_num(A[rr, j], nan=0.0).mean()) if len(rr) else np.nan
        rows.append(dict(case_id=r.case_id, j=cj[r.stock_id], t_ev=tev, t_cond=tix(first_cat(r.case_id, 'COND')),
                         t_end=tix(first_cat(r.case_id, 'END')), t_fail=tix(first_cat(r.case_id, 'FAIL')), tv=tv))
    return pd.DataFrame(rows)

CELLS = {'A_XC': ('ann', 'cond', 60, 'all'), 'A_XE': ('ann', 'end', 60, 'all'), 'A_T20': ('ann', 'time', 20, 'all'),
         'A_T40': ('ann', 'time', 40, 'all'), 'C_XE': ('cond', 'end', 60, 'all'), 'L_XC': ('ann', 'cond', 60, 'liq')}

def entries(K, cell):
    ent, ex, H, pool = CELLS[cell]; out = []
    for k in K.itertuples():
        if pool == 'liq' and not (k.tv >= 5e6):
            continue
        if ent == 'ann':
            ta = k.t_ev
        else:
            if k.t_cond < 0:
                continue
            st = [x for x in (k.t_end, k.t_fail) if x >= 0]
            if st and min(st) <= k.t_cond:
                continue
            ta = k.t_cond
        if ta < 0:
            continue
        xs = [x for x in ((k.t_cond, k.t_fail) if ex == 'cond' else (k.t_end, k.t_fail) if ex == 'end' else ()) if x >= 0]
        out.append(dict(j=k.j, cid=k.case_id, ta=ta, tb=min(ta + 9, T - 1), tx=min(xs) if xs else -1, H=H))
    return out

FEE, TAX, MINF, XS = 0.001425 * 0.28, 0.003, 20.0, 0.003

def run(E, cm=1.0, capital=1e7, Rm=Rr, REFval=REFv, ban=None):
    fee, tax, minf, xs = FEE * cm, TAX * cm, MINF * cm, XS * cm
    cash = float(capital); pos = {}; nav = np.full(T, np.nan); nav[t0] = capital
    done = set(); log = []
    byday = {}
    for k, e_ in enumerate(E):
        for t in range(e_['ta'], e_['tb'] + 1):
            byday.setdefault(t, []).append(k)
    for t in range(t0 + 1, T):
        sold = set()
        for j in list(pos):
            p = pos[j]
            if not LISTED[t:, j].any():
                cash += p['v']; log.append((p['cid'], j, p['e'], t, p['cost'], p['proc'] + p['v'], 'delist')); del pos[j]; sold.add(j); continue
            if not p['flag']:
                continue
            o = O[t, j]
            if not (o > 0):
                continue
            if o <= LD[t, j] + 1e-9:
                continue
            vo = p['v'] * o / REFval[t, j]; fr = 1.0
            if np.isfinite(A[t, j]) and vo > 0.05 * A[t, j]:
                fr = 0.05 * A[t, j] / vo
            sl = 0.5 * cm * float(tick(o)) / o + xs
            g = vo * fr * (1 - sl)
            f = max(minf, g * fee) if fee > 0 else 0.0
            tx = g * tax; net = max(g - f - tx, 0.0)
            cash += net; sold.add(j)
            if fr >= 1.0:
                log.append((p['cid'], j, p['e'], t, p['cost'], p['proc'] + net, p['why'])); del pos[j]
            else:
                p['proc'] += net; p['v'] *= (1 - fr)
        cand = [k for k in byday.get(t, []) if E[k]['cid'] not in done]
        if cand:
            cand.sort(key=lambda k: (E[k]['ta'], -AMT20[t - 1, E[k]['j']], E[k]['cid']))
            free = 5 - len(pos)
            eq = cash + sum(p['v'] * (O[t, j2] / REFval[t, j2] if O[t, j2] > 0 else 1.0) for j2, p in pos.items())
            tgt = eq / 5; av = cash
            for k in cand:
                e_ = E[k]; j = e_['j']
                if j in pos or j in sold:
                    continue
                if ban is not None and (j, t) in ban:
                    continue
                if free <= 0:
                    continue
                o = O[t, j]
                if not (o > 0) or o >= LU[t, j] - 1e-9:
                    continue
                sl = 0.5 * cm * float(tick(o)) / o + xs; px = o * (1 + sl)
                sh = int(min(tgt, av) / (px * (1 + fee)))
                if t < odd_t:
                    sh = sh // 1000 * 1000
                if sh <= 0:
                    continue
                if np.isfinite(A[t, j]):
                    mx = int(0.05 * A[t, j] / o)
                    if t < odd_t:
                        mx = mx // 1000 * 1000
                    if sh > mx:
                        sh = mx
                        if sh <= 0:
                            continue
                f = max(minf, sh * px * fee) if fee > 0 else 0.0
                cst = sh * px + f
                if cst > av + 1e-6:
                    continue
                av -= cst; cash -= cst
                pos[j] = dict(v=sh * o, e=t, cid=e_['cid'], cost=cst, flag=False, why='', proc=0.0, new=True, tx=e_['tx'], H=e_['H'])
                done.add(e_['cid']); free -= 1
        if cash > 0:
            cash += cash * RATE[t]
        tot = 0.0
        for j, p in pos.items():
            if p['new']:
                p['v'] *= CFF[t, j] / O[t, j]; p['new'] = False
            else:
                p['v'] *= 1 + Rm[t, j]
            tot += p['v']
        nav[t] = cash + tot
        for j, p in pos.items():
            if p['flag']:
                continue
            if p['tx'] >= 0 and t + 1 >= p['tx']:
                p['flag'] = True; p['why'] = 'event'
            elif t - p['e'] + 1 >= p['H']:
                p['flag'] = True; p['why'] = 'time'
    for j, p in pos.items():
        log.append((p['cid'], j, p['e'], T - 1, p['cost'], p['proc'] + p['v'], 'open_end'))
    lg = pd.DataFrame(log, columns=['case_id', 'j', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why'])
    lg['ret'] = lg.proceeds / lg.cost - 1; lg['pnl'] = lg.proceeds - lg.cost
    lg['ent_date'] = IDX[lg.ent_t.to_numpy()]; lg['exit_date'] = IDX[lg.exit_t.to_numpy()]
    return pd.Series(nav[t0:], index=IDX[t0:]), lg

def win(nav, a, b):
    idx = nav.index
    w = idx[(idx >= pd.Period(a, 'M').to_timestamp()) & (idx <= pd.Period(b, 'M').to_timestamp(how='end'))]
    pre = idx[idx < w[0]]; d0 = pre[-1] if len(pre) else w[0]
    s = nav.loc[d0:w[-1]]; r = s.pct_change().iloc[1:]
    g = float((1 + r).prod()); cagr = g ** (245 / len(r)) - 1
    dd = float((s / s.cummax() - 1).min()); sh = float(r.mean() / r.std(ddof=1) * math.sqrt(245))
    return cagr, dd, sh

def tstats(lg, a, b):
    x = lg[(lg.ent_date >= pd.Period(a, 'M').to_timestamp()) & (lg.ent_date <= pd.Period(b, 'M').to_timestamp(how='end'))]
    tot = x.pnl.sum(); top = x.pnl.sort_values(ascending=False).head(10).sum()
    return len(x), tot, top / tot if tot > 0 else float('nan'), x.ret.median()

W = {'TR': ('2008-01', '2019-03'), 'VA': ('2019-04', '2026-10'), 'FU': ('2008-01', '2026-10')}
if __name__ == '__main__' and FULLCAL:
    K = case_table(); sl = [f'S4 完整日曆 {T} 日']
    for cell in CELLS:
        E = entries(K, cell)
        for tag, Rm, RV in (('PREREG 規則', Rr, REFv), ('S1+S4', R_S1, REF_S1)):
            nav, lg = run(E, 1.0, Rm=Rm, REFval=RV)
            s_ = f'[S4 {tag}] {cell}'
            for w, (a, b) in W.items():
                c_, dd, sh = win(nav, a, b); s_ += f' {w} {c_*100:.2f}%/MDD {dd*100:.2f}%/Sh {sh:.3f}'
            n, tot, sh10, med = tstats(lg, *W['VA']); s_ += f'；驗證交易 {n} 損益 {tot:,.0f} 前10占 {sh10*100:.1f}%'
            if cell == 'A_T20':
                x = lg[lg.case_id.isin(['1516_1', '2718_1'])]
                s_ += '；' + '；'.join(f'{r.case_id} {r.ret*100:.2f}% {r.pnl:,.0f}' for r in x.itertuples())
                if tag == 'S1+S4':
                    nx, lx = run(E, 2.0, Rm=Rm, REFval=RV); s_ += f'；成本×2 驗證 {win(nx, *W["VA"])[0]*100:.2f}%'
            print(s_); sl.append(s_)
    (OUT / 'sens_fullcal.txt').write_text('\n'.join(sl) + '\n', encoding='utf-8')
elif __name__ == '__main__':
    K = case_table()
    print('案數', len(K))
    off = pd.read_csv(N5 / 'nav_main.csv.gz', index_col=0, parse_dates=True)
    tr_off = pd.read_csv(N5 / 'trades_all_cells.csv.gz', parse_dates=['ent_date', 'exit_date'])
    lines = []; navs = {}
    for cell, cm, col in [('A_T20', 1.0, 'sel_strict'), ('A_T20', 2.0, 'sel_x2'), ('A_T20', 0.0, 'sel_zero'),
                          ('A_XC', 1.0, 'A_XC_strict'), ('A_XE', 1.0, 'A_XE_strict'), ('A_T40', 1.0, 'A_T40_strict'),
                          ('C_XE', 1.0, 'C_XE_strict'), ('L_XC', 1.0, 'L_XC_strict')]:
        E = entries(K, cell); nav, lg = run(E, cm)
        navs[f'{cell}_{cm:g}'] = nav
        d = (nav - off[col].reindex(nav.index)).abs()
        rel = (nav / off[col].reindex(nav.index) - 1).abs()
        s = f'{cell} 成本×{cm:g}：可進場 {len(E)}；交易 {len(lg)}；逐日淨值最大差 {d.max():.4f} 元（相對 {rel.max():.2e}，正式檔存到小數 4 位）；'
        for w, (a, b) in W.items():
            c_, dd, sh = win(nav, a, b); s += f' {w} {c_*100:.4f}%/MDD {dd*100:.2f}%/Sh {sh:.3f}'
        if cm == 1.0:
            o_ = tr_off[tr_off.cell == cell].copy()
            m = lg.merge(o_, on=['case_id'], suffixes=('', '_o'))
            nd = int((m.ent_date != m.ent_date_o).sum() + (m.exit_date != m.exit_date_o).sum())
            s += f'；交易配對 {len(m)}/{len(o_)}，進出日不同 {nd}，報酬最大差 {(m.ret - m.ret_o).abs().max():.2e}'
            for w, (a, b) in (('VA', W['VA']),):
                n, tot, sh10, med = tstats(lg, a, b); s += f'；驗證交易 {n} 損益 {tot:,.0f} 前10占 {sh10*100:.2f}% 中位 {med*100:.2f}%'
            if cell == 'A_T20':
                lg.assign(code=[COLS[j] for j in lg.j]).to_csv(OUT / 'recompute_trades_A_T20.csv', index=False)
                selE, selK = E, K
        print(s); lines.append(s)
    pd.DataFrame(navs).to_csv(OUT / 'recompute_nav.csv', float_format='%.4f')
    (OUT / 'recompute_summary.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    # ---------------- 敏感度
    sl = []
    def rep(tag, nav, lg):
        s = tag
        for w, (a, b) in W.items():
            c_, dd, sh = win(nav, a, b); s += f' {w} {c_*100:.2f}%/MDD {dd*100:.2f}%/Sh {sh:.3f}'
        n, tot, sh10, med = tstats(lg, *W['VA']); s += f'；驗證交易 {n} 損益 {tot:,.0f} 前10占 {sh10*100:.1f}%'
        print(s); sl.append(s)
    for cell in CELLS:
        E = entries(K, cell)
        nav, lg = run(E, 1.0, Rm=R_S1, REFval=REF_S1)
        rep(f'[S1 前一日無成交用前收] {cell}', nav, lg)
        if cell == 'A_T20':
            nx, lx = run(E, 2.0, Rm=R_S1, REFval=REF_S1); rep('[S1] A_T20 成本×2', nx, lx)
            x = lg[lg.case_id.isin(['2718_1', '2540_1'])]; sl.append('S1 下 2718／2540 交易：' + x[['case_id', 'ent_date', 'exit_date', 'ret', 'pnl']].to_string())
            print(sl[-1])
    # S2：補環電 2350 2009-11-19 18:50 公告 → 可得 2009-11-20
    ex = pd.DataFrame([dict(case_id='2350_0', stock_id='2350', ev_avail='2009-11-20', tv20_pre='nan')])
    K2 = case_table(extra=ex, tv_fix=False)
    K2.loc[K2.case_id == '2350_0', 'tv'] = float(np.nan_to_num(A[np.flatnonzero(ROW[:tix('2009-11-20'), cj['2350']])[-20:], cj['2350']]).mean())
    for cell in ('A_T20', 'A_XC', 'A_T40'):
        nav, lg = run(entries(K2, cell)); rep(f'[S2 補環電 2350] {cell}', nav, lg)
        sl.append('  環電交易：' + lg[lg.case_id == '2350_0'][['ent_date', 'exit_date', 'ret', 'pnl']].to_string(header=False)); print(sl[-1])
    # S3：L_XC 用可得日前 20 日均成交值
    K3 = case_table(tv_fix=True)
    m = K.merge(K3[['case_id', 'tv']], on='case_id', suffixes=('', '_fix'))
    chg = m[(m.tv >= 5e6) != (m.tv_fix >= 5e6)]
    sl.append(f'S3 tv20_pre 與「可得日前 20 日」不同的案 {int((abs(m.tv - m.tv_fix) > 1).sum())}；跨 500 萬門檻 {len(chg)}：' + chg[['case_id', 'tv', 'tv_fix']].to_string())
    print(sl[-1])
    nav, lg = run(entries(K3, 'L_XC')); rep('[S3 L_XC 可得日前成交值]', nav, lg)
    (OUT / 'sens_summary.txt').write_text('\n'.join(sl) + '\n', encoding='utf-8')
