#!/usr/bin/env python3
"""MON-37 獨立重算 NEW-01 CB 引擎（不 import cblib／run.py；照 PREREG.txt 文字自己寫）。python3 -I -B m02_engine.py
輸出：stdout（tee -a m02_out.txt）、monitor/m02_nav_<格>.csv.gz、monitor/m02_trades_<格>.csv.gz、monitor/m02_summary.json。
變體：
  主重算  AGE＝依「交易日」計（與研究員相同）、起點 2007-12-28 收盤＝本金（研究員實際作法，第一個交易日 2007-12-31）
  V_ROWAGE  AGE 依 PREREG 字面「生命段第 20 列」（列數）
  V_START0102  照 PREREG 字面：2007-12-31 收盤＝本金、2008-01-02 開盤起交易
  V_RATELAG  定存利率延後 2 個月（catalog 月表可得日口徑）
"""
import sys, json, math, glob, time
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); AG = RS / 'agents'; OUT = AG / 'new01' / 'monitor'
END = pd.Timestamp('2026-10-22')
FEE, MINFEE, TAX, XS = 0.001425 * 0.28, 20.0, 0.001, 0.005
t_0 = time.time()

# ---------------- 讀資料（自己寫）
fs = sorted(glob.glob(str(RS / 'raw/ext_cb/cb_daily/cb_daily_*.csv.gz')))
raw = pd.concat([pd.read_csv(f, dtype={'cb_id': str}, usecols=['date', 'cb_id', 'trade_type', 'close', 'open', 'units', 'next_ref', 'next_limit_up', 'next_limit_down'])
                 for f in fs], ignore_index=True)
raw = raw[raw.trade_type == '等價'].drop(columns='trade_type')
raw['date'] = pd.to_datetime(raw['date'])
cal_all = np.array(sorted(raw['date'].unique()))
tix = {d: i for i, d in enumerate(cal_all)}
raw['ti'] = raw['date'].map(tix).astype(int)
raw = raw.sort_values(['cb_id', 'ti']).reset_index(drop=True)
brk = (raw['cb_id'] != raw['cb_id'].shift(1)) | (raw['ti'].diff() > 10)
raw['seg'] = brk.cumsum() - 1
g = raw.groupby('seg')
seg_first = g['ti'].min().to_numpy(); seg_last = g['ti'].max().to_numpy(); seg_cb = g['cb_id'].first().to_numpy()
T = int((cal_all <= np.datetime64(END)).sum())
CAL = pd.DatetimeIndex(cal_all[:T])
keep = seg_first < T
segs = np.flatnonzero(keep); M = len(segs); col = -np.ones(len(seg_first), int); col[segs] = np.arange(M)
r = raw[(raw['ti'] < T) & keep[raw['seg'].to_numpy()]]
tt = r['ti'].to_numpy(); jj = col[r['seg'].to_numpy()]
def dense(v, fill=np.nan):
    A = np.full((T, M), fill); A[tt, jj] = v; return A
C = dense(r['close'].to_numpy(float)); O = dense(r['open'].to_numpy(float)); UN = dense(r['units'].to_numpy(float))
NREF = dense(r['next_ref'].to_numpy(float))
LU = dense(r['next_limit_up'].to_numpy(float)); LD = dense(r['next_limit_down'].to_numpy(float))
ROW = np.zeros((T, M), bool); ROW[tt, jj] = True
TRD = ROW & (np.nan_to_num(C) > 0) & (np.nan_to_num(O) > 0)
UN = np.where(TRD, np.nan_to_num(UN), 0.0)
FIRST = seg_first[segs]; LASTR = seg_last[segs].astype(float); LASTR[LASTR >= T] = np.inf
# 生命段最後一列的 next_ref（期間內）
LASTREF = np.full(M, np.nan)
for j in range(M):
    rr_ = np.flatnonzero(ROW[:, j])
    if len(rr_): LASTREF[j] = NREF[rr_[-1], j]
# 列數年齡（PREREG 字面）
ROWAGE = np.cumsum(ROW, axis=0)
DAYAGE = np.arange(T)[:, None] - FIRST[None, :] + 1
# 前一列 next_limit（同一段）
def prev_row_val(A):
    out = np.full((T, M), np.nan); last = np.full(M, np.nan)
    for t in range(T):
        out[t] = last
        m = ROW[t]; last = np.where(m, A[t], last)
    return out
LUp = prev_row_val(LU); LDp = prev_row_val(LD)
# 20 日流動性
cs_tr = np.vstack([np.zeros(M), np.cumsum(TRD, 0)]); cs_u = np.vstack([np.zeros(M), np.cumsum(UN, 0)])
lo = np.maximum(np.arange(T) - 19, 0)
NTR = cs_tr[1:] - cs_tr[lo]; USUM = cs_u[1:] - cs_u[lo]
print(f'資料 {T} 日 {CAL[0].date()}～{CAL[-1].date()}，生命段 {M}，載入 {time.time()-t_0:.1f}s', flush=True)

# 利率
a = pd.read_csv(RS / 'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz')
a = a[a['銀行'] == '第一銀行']
rate_m = {(int(y) // 100 + 1911, int(y) % 100): float(v) for y, v in zip(a['年月'], a['定存利率-一年期-機動']) if np.isfinite(v)}
def daily_rate(lag=0):
    out = np.zeros(T); keys = sorted(rate_m)
    for t, d in enumerate(CAL):
        y, m = d.year, d.month - lag
        while m <= 0: y -= 1; m += 12
        cand = [k for k in keys if k <= (y, m)]
        out[t] = (1 + rate_m[cand[-1]] / 100) ** (1 / 245) - 1
    return out
RATE = daily_rate(0)

def tick(p): return 0.05 if p < 150 else (1.0 if p < 1000 else 5.0)

def run(U, TP, cost=1.0, start='2007-12-28', age='day', rate=None, cap=1e7, settle_mult=1.0, idle=True, settle='last', mark='last', ban=None):
    # settle='ref'：下櫃結清改用生命段最後一列的 next_ref（官方參考價）；mark='ref'：沒成交的日子以當日列的 next_ref 估值（只影響淨值，不影響交易）
    rate = RATE if rate is None else rate
    AGE = DAYAGE if age == 'day' else ROWAGE
    with np.errstate(invalid='ignore'):
        SIG = TRD & (AGE >= 20) & (NTR >= 8) & (USUM >= 100) & (C >= 95 - 1e-9) & (C <= U + 1e-9)
    if ban is not None:
        SIG = SIG & ~ban
    t0 = int(np.searchsorted(CAL.values, np.datetime64(start)))
    cash = cap; hold = {}; nav = np.full(T, np.nan); nav[t0] = cap; trades = []; inv = np.zeros(T)
    fee, mfee, tax, xs = FEE * cost, MINFEE * cost, TAX * cost, XS * cost
    def sell_net(q, px):
        sl = 0.5 * cost * tick(px) / px + xs
        gross = q * px * 1000 * (1 - sl)
        f = max(mfee, gross * fee) if cost > 0 else 0.0
        return gross - f - gross * tax
    for t in range(t0 + 1, T):
        done = set()
        for j in list(hold):
            h = hold[j]
            if t > LASTR[j]:
                if settle == 'ref':
                    h['lp'] = LASTREF[j]
                v = max(sell_net(h['q'], h['lp']), 0) * settle_mult
                cash += v; h['proc'] += v
                trades.append(dict(j=j, sig=h['sig'], ent=h['ent'], ex=t, why='settle', q0=h['q0'], cost=h['cost'], proc=h['proc'], epx=h['epx'], xpx=h['lp']))
                del hold[j]; done.add(j)
        for j in list(hold):
            h = hold[j]
            if not h['why'] or not TRD[t, j]:
                continue
            o = O[t, j]
            if np.isfinite(LDp[t, j]) and o <= LDp[t, j] + 1e-9:
                continue
            q = min(h['q'], int(math.floor(0.2 * UN[t, j] + 1e-9)))
            if q <= 0:
                continue
            v = sell_net(q, o); cash += v; h['proc'] += v; h['q'] -= q; h['samt'] += q * o; done.add(j)
            if h['q'] == 0:
                trades.append(dict(j=j, sig=h['sig'], ent=h['ent'], ex=t, why=h['why'], q0=h['q0'], cost=h['cost'], proc=h['proc'], epx=h['epx'], xpx=h['samt'] / h['q0']))
                del hold[j]
        cands = [j for j in np.flatnonzero(SIG[t - 1]) if j not in hold and j not in done]
        if cands:
            cands.sort(key=lambda j: (C[t - 1, j], -USUM[t - 1, j], j))
            eq = cash + sum(h['q'] * (O[t, k] if TRD[t, k] else h['lp']) * 1000 for k, h in hold.items())
            tgt = eq / 20
            for j in cands:
                if len(hold) >= 20: break
                if not TRD[t, j]: continue
                o = O[t, j]
                if np.isfinite(LUp[t, j]) and o >= LUp[t, j] - 1e-9: continue
                px = o * (1 + 0.5 * cost * tick(o) / o + xs)
                q = int(min(tgt, cash) / (px * 1000 * (1 + fee)))
                q = min(q, int(math.floor(0.2 * UN[t, j] + 1e-9)))
                if q <= 0: continue
                f = max(mfee, q * px * 1000 * fee) if cost > 0 else 0.0
                c = q * px * 1000 + f
                if c > cash + 1e-6: continue
                cash -= c
                hold[j] = dict(q=q, q0=q, sig=t - 1, ent=t, cost=c, proc=0.0, epx=o, lp=o, why='', samt=0.0)
        if idle:
            cash += cash * rate[t]
        mv = 0.0
        for j, h in hold.items():
            if TRD[t, j]: h['lp'] = C[t, j]
            if mark == 'ref' and not TRD[t, j] and ROW[t, j] and np.isfinite(NREF[t, j]):
                h['lp'] = NREF[t, j]
            mv += h['q'] * h['lp'] * 1000
        nav[t] = cash + mv; inv[t] = mv / nav[t]
        for j, h in hold.items():
            if h['why'] or not TRD[t, j]: continue
            if TP is not None and C[t, j] >= TP - 1e-9: h['why'] = 'tp'
            elif C[t, j] < 80 - 1e-9: h['why'] = 'stop'
    for j, h in hold.items():
        trades.append(dict(j=j, sig=h['sig'], ent=h['ent'], ex=T - 1, why='open_end', q0=h['q0'], cost=h['cost'], proc=h['proc'] + h['q'] * h['lp'] * 1000, epx=h['epx'], xpx=h['lp']))
    tr = pd.DataFrame(trades)
    tr['code'] = [f'{seg_cb[segs[j]]}' for j in tr['j']]
    tr['ent_date'] = CAL[tr['ent'].to_numpy()]; tr['exit_date'] = CAL[tr['ex'].to_numpy()]; tr['sig_date'] = CAL[tr['sig'].to_numpy()]
    tr['pnl'] = tr['proc'] - tr['cost']; tr['ret'] = tr['proc'] / tr['cost'] - 1
    return pd.Series(nav[t0:], index=CAL[t0:]), tr, pd.Series(inv[t0:], index=CAL[t0:])

def stats(nav, a, b):
    nav = nav.dropna(); a0 = pd.Timestamp(a + '-01'); b1 = pd.Period(b, 'M').to_timestamp(how='end')
    pre = nav[nav.index < a0]; base = pre.index[-1] if len(pre) else nav.index[0]
    s = nav.loc[base:b1]; r = s.pct_change().dropna(); n = len(r)
    cagr = (s.iloc[-1] / s.iloc[0]) ** (245 / n) - 1
    mdd = float((s / s.cummax() - 1).min()); sh = float(r.mean() / r.std(ddof=1) * math.sqrt(245))
    return dict(CAGR=float(cagr), MDD=mdd, Sharpe=sh, n=n)

def tstats(tr, a, b):
    a0 = pd.Timestamp(a + '-01'); b1 = pd.Period(b, 'M').to_timestamp(how='end')
    x = tr[(tr.ent_date >= a0) & (tr.ent_date <= b1)]
    pn = x.pnl.sort_values(ascending=False)
    return dict(n=int(len(x)), top10_share=float(pn.iloc[:10].sum() / pn.sum()) if pn.sum() > 0 else None, total_pnl=float(pn.sum()),
                why=x.why.value_counts().to_dict())

W = dict(train=('2008-01', '2019-04'), valid=('2019-05', '2026-10'), full=('2008-01', '2026-10'))
summary = {}
def report(lab, nav, tr):
    o = {k: stats(nav, *v) for k, v in W.items()}
    o['trades'] = {k: tstats(tr, *v) for k, v in W.items()}
    o['n_trades_all'] = int(len(tr)); o['why_all'] = tr.why.value_counts().to_dict()
    s = tr[tr.why == 'settle']
    o['settle_px'] = dict(n=int(len(s)), median=float(s.xpx.median()) if len(s) else None, min=float(s.xpx.min()) if len(s) else None)
    summary[lab] = o
    print(f"{lab:28s} 訓練 {o['train']['CAGR']*100:6.2f}% MDD {o['train']['MDD']*100:6.2f}% Sh {o['train']['Sharpe']:.2f} 交易 {o['trades']['train']['n']:3d} | "
          f"驗證 {o['valid']['CAGR']*100:6.2f}% MDD {o['valid']['MDD']*100:6.2f}% Sh {o['valid']['Sharpe']:.2f} 交易 {o['trades']['valid']['n']:3d} 前10占 {o['trades']['valid']['top10_share']} | "
          f"全期 {o['full']['CAGR']*100:6.2f}% 總筆數 {len(tr)} {o['why_all']} 結清中位 {o['settle_px']['median']}", flush=True)

cells = {'P101_TP120': (101, 120), 'P101_TP130': (101, 130), 'P101_HOLD': (101, None), 'P105_TP120': (105, 120), 'P105_TP130': (105, 130), 'P105_HOLD': (105, None)}
if __name__ == '__main__':
    which = sys.argv[1:] or list(cells)
    for name in which:
        U, TP = cells[name]
        nav, tr, inv = run(U, TP); report(name + ' strict', nav, tr)
        nav.rename('nav').to_frame().to_csv(OUT / f'm02_nav_{name}.csv.gz', float_format='%.4f')
        tr.drop(columns=['j']).to_csv(OUT / f'm02_trades_{name}.csv.gz', index=False, float_format='%.6f')
        if name == 'P101_TP120':
            n2, t2, _ = run(U, TP, cost=2.0); report(name + ' x2', n2, t2)
            n0, t0_, _ = run(U, TP, cost=0.0); report(name + ' zero', n0, t0_)
            nr, trr, _ = run(U, TP, age='row'); report(name + ' V_ROWAGE', nr, trr)
            ns, trs, _ = run(U, TP, start='2007-12-31'); report(name + ' V_START0102', ns, trs)
            nl, trl, _ = run(U, TP, rate=daily_rate(2)); report(name + ' V_RATELAG2', nl, trl)
            nd1, td1, _ = run(U, TP, settle_mult=0.9); report(name + ' D1_settle90', nd1, td1)
            nd2, td2, _ = run(U, TP, idle=False); report(name + ' D2_cash0', nd2, td2)
            pd.DataFrame(dict(x2=n2, zero=n0, rowage=nr, start0102=ns, ratelag=nl, d1=nd1, d2=nd2)).to_csv(OUT / 'm02_nav_P101_TP120_variants.csv.gz', float_format='%.4f')
            trs.drop(columns=['j']).to_csv(OUT / 'm02_trades_P101_TP120_start0102.csv.gz', index=False, float_format='%.6f')
        if name == 'P105_HOLD':
            n2, t2, _ = run(U, TP, cost=2.0); report(name + ' x2', n2, t2)
    json.dump(summary, open(OUT / f'm02_summary_{"_".join(which) if sys.argv[1:] else "all"}.json', 'w'), ensure_ascii=False, indent=1, default=str)
    print(f'完成 {time.time()-t_0:.1f}s', flush=True)
