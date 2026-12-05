#!/usr/bin/env python3
"""REP-138 獨立複製：S135 M|SOXMA_200|fut|1.0（A）與 S138 凍結 G2 INV_e50_k1.0（B）。
只依 PREREG／ADDENDUM／FROZEN 文字自己寫；沒有讀原研究的程式與結果檔。
輸入：本資料夾 base_daily.csv.gz（build_base.py 用正式引擎重建，收盤淨值與 navs_official 逐日差 0）、
     費半 raw/ext_usmkt/tables/best/SOX.csv.gz、對齊表 tw_us_alignment.csv.gz、台指期 raw/ext_taifex/tables/fut_daily_TX.csv.gz（只讀、不複製）、
     00632R／0050 日 K raw/tsd_extra/daily/。
用法：python3 -I -B rep138.py   輸出 results_rep138.json（只有彙總數字，不含期交所原始資料）。"""
import json, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE.parents[1] / 'raw'
ANN = 245

base = pd.read_csv(HERE / 'base_daily.csv.gz', parse_dates=['date']).set_index('date')
DATES = base.index
navC, navO, SF = base.navC.to_numpy(), base.navO.to_numpy(), base.stockfrac.fillna(0.0).to_numpy()
e50C, e50O = base.e50C.to_numpy(), base.e50O.to_numpy()
EXEC = base.exec_day.to_numpy().astype(bool)

# ---------------- 訊號 SOXMA_200
sox = pd.read_csv(RAW / 'ext_usmkt/tables/best/SOX.csv.gz', parse_dates=['date']).set_index('date').sort_index()['close'].dropna()
ma = sox.rolling(200).mean()
al = pd.read_csv(RAW / 'ext_usmkt/tables/tw_us_alignment.csv.gz', parse_dates=['tw_date', 'us_close_date']).set_index('tw_date')


def soxma_risk(t):
    ud = al.loc[t, 'us_close_date']
    i = sox.index.searchsorted(ud, side='right') - 1          # 對齊後最後一個費半收盤（≤ us_close_date）
    return bool(sox.iloc[i] < ma.iloc[i])


RISK = np.array([soxma_risk(t) for t in DATES])

# ---------------- 成本
CS_BUY, CS_SELL, CE_BUY, CE_SELL = 0.004399, 0.007399, 0.000899, 0.001899     # S135／S134 個股、0050 單邊（掃回用）


def sweep_cost(amt, sf):
    if amt >= 0:
        return amt * (sf * CS_BUY + (1 - sf) * CE_BUY)
    return -amt * (sf * CS_SELL + (1 - sf) * CE_SELL)


ETF_BUY = 0.000399 + 0.001                 # 手續費＋滑價
ETF_SELL = 0.000399 + 0.001 + 0.001        # 手續費＋證交稅 0.1%＋滑價

# ---------------- 台指期近月
tx = pd.read_csv(RAW / 'ext_taifex/tables/fut_daily_TX.csv.gz', dtype={'expiry': str}, parse_dates=['date'])
tx = tx[(tx.session == 'regular') & (tx.is_spread == 0) & (tx.expiry.str.len() == 6)]
LAST = tx[tx.volume > 0].groupby('expiry')['date'].max()                     # 最後交易日＝volume>0 的最後一天
TXO = tx.pivot_table(index='date', columns='expiry', values='open', aggfunc='first')
TXC = tx.pivot_table(index='date', columns='expiry', values='close', aggfunc='first')
FCAL = TXC.index
del tx


def next_tday(t):
    i = FCAL.searchsorted(t, side='right')
    return FCAL[i]


def front(t_after):
    """最後交易日晚於 t_after 的最近到期契約"""
    c = LAST[LAST > t_after]
    return c.sort_index().index[0]


def fut_cost(n, px):
    return abs(n) * (50.0 + 0.00002 * 200.0 * px)


def run_fut(i0, i1, h=1.0, costmult=1.0, slip_pts=0.0, post=False):
    """A：X 不動，風險高時放空 h×stockfrac[t−1]×X 開盤值的 TX 近月。回傳總值序列（含 i0−1 起點）。"""
    Xc = navC[i0 - 1]; C = 0.0; n = 0.0; cur = None
    out = [Xc]; nadj = 0; ncost = 0.0; minC = 0.0; hedged = 0
    for i in range(i0, i1 + 1):
        t = DATES[i]
        Xo = Xc * navO[i] / navC[i - 1]
        if n > 0:                                            # 隔夜：同一契約 前收→今開
            C += -n * 200.0 * (TXO.at[t, cur] - TXC.at[prev_ft, cur])
        if i == i0 or EXEC[i]:
            sf = SF[i - 1]
            if C != 0.0:
                c = sweep_cost(C, sf) * costmult; Xo += C - c; ncost += c; C = 0.0
            if cur is None or n == 0:
                cur = front(t - pd.Timedelta(days=1))           # 今天可持有的近月（最後交易日 ≥ 今天；換月規則保證不會在最後交易日當天持有）
                if LAST[cur] <= t:
                    cur = front(t)
            po = TXO.at[t, cur]
            if post:
                sf = SF[i]                                     # 變體：用執行日收盤（換股後）個股比例，非 PREREG
            tgt = h * sf * Xo / (200.0 * po) if RISK[i] else 0.0
            if abs(tgt - n) > 1e-12:
                c = (fut_cost(tgt - n, po) + abs(tgt - n) * 200 * slip_pts) * costmult; C -= c; ncost += c; nadj += 1
            n = tgt
        if n > 0:
            C += -n * 200.0 * (TXC.at[t, cur] - TXO.at[t, cur])
            hedged += 1
            nt = next_tday(t)
            if LAST[cur] <= nt:                                 # 最後交易日前一交易日收盤換月
                new = front(nt)
                c = (fut_cost(n, TXC.at[t, cur]) + fut_cost(n, TXC.at[t, new]) + 2 * n * 200 * slip_pts) * costmult
                C -= c; ncost += c; cur = new
        prev_ft = t
        Xc = Xo * navC[i] / navO[i]
        out.append(Xc + C)
        minC = min(minC, C / (Xc + C))
    return np.array(out), dict(n_adj=nadj, cost=ncost, hedged_days=hedged, minC_frac=minC)


# ---------------- 00632R／0050 價格
fs = sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet')))
L = []
for f in fs:
    d = pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'volume'])
    L.append(d[d.code.isin(['00632R', '0050'])])
E = pd.concat(L); E['date'] = pd.to_datetime(E['date'])
R = E[E.code == '00632R'].set_index('date').sort_index()
Z = E[E.code == '0050'].set_index('date').sort_index()
adj = np.where(R.index < '2024-12-11', 7.0, 1.0)                          # 2024-12-11 反分割 7 合 1；TWT49U 無 00632R 除息
RO = (R.open * adj).reindex(DATES); RC = (R.close * adj).reindex(DATES)
RV = R.volume.reindex(DATES).fillna(0)
ZO = Z.open.reindex(DATES); ZV = Z.volume.reindex(DATES).fillna(0)
rr = (RC / RC.ffill().shift(1) - 1).dropna()
JUMP = rr[rr.abs() > 0.08]                                                 # 資料檢查：大跳動
TRADE_R = (RV > 0) & RO.notna() & (RO > 0)
TRADE_Z = (ZV > 0) & ZO.notna() & (ZO > 0)
RO, RC = RO.to_numpy(), RC.to_numpy()
TRADE_R, TRADE_Z = TRADE_R.to_numpy(), TRADE_Z.to_numpy()


def run_inv(i0, i1, k=1.0, costmult=1.0, post=False):
    """B（S138 G2 fund=e50）：風險高時從 0050 底倉賣出 V*＝min(k×sf×X, (1−sf)×X)，買等額 00632R；每個調整日先把 V＋Y（＋成本帳 C）掃回 X。"""
    Xc = navC[i0 - 1]; Y = 0.0; V = 0.0; C = 0.0; lastR = None
    out = [Xc]; pending = False; ncap = 0; nadj = 0; ndefer = 0; ncost = 0.0; hedged = 0
    for i in range(i0, i1 + 1):
        Xo = Xc * navO[i] / navC[i - 1]
        Yo = Y * e50O[i] / e50C[i - 1]
        if V != 0.0 and TRADE_R[i]:
            Vo = V * RO[i] / lastR
        else:
            Vo = V
        if i == i0 or EXEC[i]:
            pending = True
        if pending:
            if TRADE_R[i] and TRADE_Z[i]:
                pending = False; sf = SF[i - 1]
                s = Vo + Yo + C
                c = sweep_cost(s, sf) * costmult; Xo += s - c; ncost += c
                tgt = 0.0
                if post:
                    sf = SF[i]                                 # 變體：同上，非 PREREG
                if RISK[i]:
                    tgt = k * sf * Xo
                    if tgt > (1 - sf) * Xo:
                        tgt = (1 - sf) * Xo; ncap += 1
                dV = tgt - Vo
                cR = (dV * ETF_BUY if dV > 0 else -dV * ETF_SELL) * costmult
                dS = tgt - (-Yo)                                   # >0：多賣 0050
                cZ = (dS * ETF_SELL if dS > 0 else -dS * ETF_BUY) * costmult
                C = -(cR + cZ); ncost += cR + cZ
                if abs(dV) > 1e-9 or abs(dS) > 1e-9:
                    nadj += 1
                Vo = tgt; Yo = -tgt
            else:
                ndefer += 1
        # 收盤
        Xc = Xo * navC[i] / navO[i]
        Y = Yo * e50C[i] / e50O[i]
        if TRADE_R[i]:
            V = Vo * RC[i] / RO[i]; lastR = RC[i]
        else:
            V = Vo
        if lastR is None or TRADE_R[i]:
            lastR = RC[i] if TRADE_R[i] else lastR
        if V > 0:
            hedged += 1
        out.append(Xc + Y + V + C)
    return np.array(out), dict(n_adj=nadj, cost=ncost, cap_hits=ncap, defer_days=ndefer, hedged_days=hedged)


def metrics(nv):
    nv = np.asarray(nv, float); r = nv[1:] / nv[:-1] - 1
    cagr = (nv[-1] / nv[0]) ** (ANN / len(r)) - 1
    mdd = float((nv / np.maximum.accumulate(nv) - 1).min())
    sh = float(r.mean() / r.std(ddof=1) * np.sqrt(ANN))
    return dict(cagr=round(float(cagr), 6), mdd=round(mdd, 6), sharpe=round(sh, 4), calmar=round(float(cagr / abs(mdd)), 4), n=len(r))


def idx(d):
    return int(DATES.searchsorted(pd.Timestamp(d)))


PER = {'train': (idx('2015-07-02'), int(DATES.searchsorted(pd.Timestamp('2021-12-31'), side='right')) - 1),
       'valid': (idx('2022-01-01'), len(DATES) - 1)}
res = dict(data=dict(daily_moves_over_8pct_00632R=[(str(a.date()), round(float(b), 4)) for a, b in JUMP.items()],
                     risk_frac_exec_days={p: float(RISK[[i for i in range(a, b + 1) if EXEC[i] or i == a]].mean()) for p, (a, b) in PER.items()},
                     n_exec={p: int(EXEC[a:b + 1].sum()) for p, (a, b) in PER.items()}))
for p, (a, b) in PER.items():
    R0 = metrics(navC[a - 1:b + 1])
    na, ia = run_fut(a, b); nb, ib = run_inv(a, b)
    res[p] = dict(period=[str(DATES[a].date()), str(DATES[b].date())], base=R0,
                  A_fut=dict(**metrics(na), **ia), B_G2=dict(**metrics(nb), **ib),
                  A_fut_cost0=metrics(run_fut(a, b, costmult=0)[0]), B_G2_cost0=metrics(run_inv(a, b, costmult=0)[0]),
                  A_fut_slip1pt=metrics(run_fut(a, b, slip_pts=1.0)[0]),
                  B_k05=metrics(run_inv(a, b, k=0.5)[0]),
                  A_fut_sfpost=metrics(run_fut(a, b, post=True)[0]), B_G2_sfpost=metrics(run_inv(a, b, post=True)[0]),
                  sf_prev_at_risk_adj=float(np.mean([SF[i - 1] for i in range(a, b + 1) if (EXEC[i] or i == a) and RISK[i]])),
                  sf_post_at_risk_adj=float(np.mean([SF[i] for i in range(a, b + 1) if (EXEC[i] or i == a) and RISK[i]])))
    # 變體：風險高的換股月份（用來檢查訊號時點敏感度）
    res[p]['risk_months'] = [str(DATES[i].date()) for i in range(a, b + 1) if (EXEC[i] or i == a) and RISK[i]]
    pd.DataFrame({'date': DATES[a - 1:b + 1], 'base': navC[a - 1:b + 1], 'A_fut': na, 'B_G2': nb}).to_csv(HERE / f'nav_{p}.csv.gz', index=False)
json.dump(res, open(HERE / 'results_rep138.json', 'w'), ensure_ascii=False, indent=1)
for p in PER:
    print(p, res[p]['period'])
    for kk in ('base', 'A_fut', 'B_G2', 'A_fut_cost0', 'B_G2_cost0', 'A_fut_slip1pt', 'B_k05', 'A_fut_sfpost', 'B_G2_sfpost', 'sf_prev_at_risk_adj', 'sf_post_at_risk_adj'):
        print('  ', kk, res[p][kk])
    print('  risk months', res[p]['risk_months'])
print(res['data'])
