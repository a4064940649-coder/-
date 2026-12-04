#!/usr/bin/env python3
"""S121 台指選擇權 Put/Call Ratio（未平倉比）擇時，用 TX 執行：共用函式。
（資料讀法、換月、成本、績效函式沿用 S119 的 s119lib.py，複製過來以便凍結 sha。）
資料（全部本機既有，不抓外部）：
  PCR：/home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv（date,pcr；期交所「買賣權未平倉量比率%」，2010-01-04 起）
  TX 日盤逐契約日行情：/home/user/chijiun/tx-flow-trend-backtest/input/{prices,all_contracts}.csv（2016-10-05～2026-10-05）
  加權指數（2010～2016 長歷史描述）：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv
  SURGE：xq_scripts/site/navs_official.csv.gz 的 'E0|W10_70'（只算相關與組合）
訊號：交易日 d 收盤後公布的 PCR[d]，對「到 d 為止（含 d）最近 W 個 PCR 公布日」的滾動分位數 q。全部只用 d 當天盤後已知的數字。
成交（兩種都算；都不用當日收盤）：
  open  ：d+1 的 TX 日盤開盤（08:45）成交；d 收盤→d+1 開盤的隔夜仍是舊部位。（主判定）
  nclose：d+1 的 TX 日盤收盤（13:45）成交。（另報）
契約與換月：H(d)＝最後交易日嚴格晚於 d 的最近月份契約；結算日前一交易日收盤換月，換月兩腿各收一邊成本。
曝險：名目＝淨值 × 1（每日重設、口數不取整），空手現金 0 利率。
"""
import hashlib, math
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
TXDIR = Path('/home/user/chijiun/tx-flow-trend-backtest')
TAIEX = REPO / 'research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv'
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
PCR = Path('/home/user/jonatw/finlab-txd/data/raw/taifex_pcr.csv')
SURGE_COL = 'E0|W10_70'
ANN = 245

TRAIN = ('2016-10-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
LONG = ('2010-01-01', '2016-09-30')

MULT = {'TX': 200, 'MTX': 50, 'TMF': 10}
TAX = 0.00002
FEE = 50.0
PRIMARY_SLIP = 2.0
LEV_CAP = 1.5
MARGIN_IM = 0.15      # 原始保證金占名目（假設，本機沒有期交所保證金表；沿用 S103／S114／S117）
MARGIN_MM = 0.75      # 維持保證金＝原始 × 0.75（假設）

MDD_GAP = 0.08        # 判定：MDD 至少比買進持有淺 8 個百分點

# 名稱: (滾動窗 W, 分位數 q, 條件方向, 條件成立時部位, 不成立時部位)
#   'gt'：PCR[d] > 分位數；'lt'：PCR[d] < 分位數
GRIDS = {
    'G1_HI50_LF': (250, 0.50, 'gt', 1, 0),     # PCR 高於 250 日中位數 → 做多；否則空手（順向：賣權未平倉多＝偏多）
    'G2_HI60_LF': (250, 0.60, 'gt', 1, 0),     # PCR 高於 250 日 60 分位 → 做多；否則空手
    'G3_HI50_W60_LF': (60, 0.50, 'gt', 1, 0),  # 短窗：PCR 高於 60 日中位數 → 做多；否則空手
    'G4_LO50_LF': (250, 0.50, 'lt', 1, 0),     # 鏡像（反向假設）：PCR 低於 250 日中位數 → 做多；否則空手
    'G5_AVOID20': (250, 0.20, 'lt', 0, 1),     # 只避極低：PCR 低於 250 日 20 分位 → 空手；否則做多
    'G6_HI50_LS': (250, 0.50, 'gt', 1, -1),    # PCR 高於 250 日中位數 → 做多；否則反手做空
}
EXECS = ('open', 'nclose')



def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_tx():
    near = pd.read_csv(TXDIR / 'input/prices.csv', encoding='utf-8-sig', parse_dates=['date']).sort_values('date').reset_index(drop=True)
    allc = pd.read_csv(TXDIR / 'input/all_contracts.csv', encoding='utf-8-sig', parse_dates=['date'])
    return near, allc


def load_taiex(tx_dates=None, end='2026-10-05'):
    tw = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date').drop_duplicates('date')
    tw = tw[(tw['close'] > 0) & (tw['date'] <= pd.Timestamp(end))]
    if tx_dates is not None:
        lo, hi = tx_dates.min(), tx_dates.max()
        inside = (tw['date'] >= lo) & (tw['date'] <= hi)
        tw = tw[~inside | tw['date'].isin(set(tx_dates))]   # 重疊期只留 TX 也有交易的日子（剔除 2026-09-20 週日壞列）
    return tw.set_index('date')


def load_pcr():
    d = pd.read_csv(PCR, parse_dates=['date']).sort_values('date')
    return d.set_index('date')['pcr']


def target_series(pcr, W, q, side, pos_true, pos_false):
    """pcr：以 PCR 公布日為索引的序列。回傳每個公布日 d 收盤後的目標部位。
    分位數＝到 d 為止（含 d）最近 W 個公布日的滾動分位數（線性內插），滿 W 筆才有值；暖機不足＝0（空手）。相等視為條件不成立。"""
    thr = pcr.rolling(W, min_periods=W).quantile(q)
    cond = (pcr > thr) if side == 'gt' else (pcr < thr)
    p = pd.Series(np.where(cond, float(pos_true), float(pos_false)), index=pcr.index)
    p[thr.isna()] = 0.0
    return p, thr


def target_on(dates, pcr, g):
    """對齊到交易日序列 dates：交易日 d 若沒有 PCR，沿用前一個有 PCR 的交易日的目標部位（不補值、不用未來）。"""
    p, _ = target_series(pcr, *GRIDS[g])
    return p.reindex(pd.DatetimeIndex(dates), method='ffill').fillna(0.0).values


def expiry_map(allc):
    ld = allc.groupby('contract')['date'].max()
    end = allc['date'].max()
    return ld.where(ld < end, pd.Timestamp('2099-12-31'))


def held_contracts(near, allc):
    """H(d)：最後交易日嚴格晚於 d 的最近月份契約（依到期日排序）。"""
    exp = expiry_map(allc).sort_values(kind='stable')
    names = list(exp.index); ex = exp.values
    # 尚未到期的契約（2099）依契約代號排序
    order = sorted(range(len(names)), key=lambda i: (ex[i], names[i]))
    names = [names[i] for i in order]; ex = np.array([ex[i] for i in order])
    out = []
    for d in near['date'].values:
        k = int(np.searchsorted(ex, d, side='right'))
        out.append(names[k])
    return out


def side_pts(price, slip, mult=200, fee_mult=1.0):
    return TAX * price + FEE * fee_mult / mult + slip


class Market:
    """把逐契約行情整理成模擬用陣列：每個交易日 i（i≥1）的持有契約 H(i)，以及該契約在 i−1 的收盤、i 的開高低收。"""

    def __init__(self, near, allc):
        self.dates = pd.DatetimeIndex(near['date'])
        self.H = held_contracts(near, allc)
        px = allc.set_index(['contract', 'date']).sort_index()
        n = len(self.dates)
        self.pc = np.full(n, np.nan); self.o = np.full(n, np.nan); self.c = np.full(n, np.nan)
        self.hi = np.full(n, np.nan); self.lo = np.full(n, np.nan)
        for i in range(1, n):
            h = self.H[i]
            try:
                a = px.loc[(h, self.dates[i - 1])]; b = px.loc[(h, self.dates[i])]
            except KeyError:
                continue
            self.pc[i] = a['close']; self.o[i] = b['open']; self.c[i] = b['close']; self.hi[i] = b['high']; self.lo[i] = b['low']
        self.roll = np.array([False] + [self.H[i] != self.H[i - 1] for i in range(1, n)])   # roll[i]：在 i−1 收盤由 H(i−1) 換到 H(i)


def simulate(mk, p, exec_mode, slip=PRIMARY_SLIP, mult=200, cost_mult=1.0, fee_mult=1.0, lev=1.0, end=None):
    """p：對齊 mk.dates 的目標部位陣列（p[i]＝第 i 日加權收盤後決定）。回傳 DataFrame（index=日期，自第 1 日起）：
    net、gross、cost、pos_on（隔夜部位）、pos_day（日內部位）、sides（成交邊數）。
    close：p[i−1] 在 i−1 收盤成交，整個區間 i 持有。
    open ：p[i−1] 在 i 開盤成交；隔夜（i−1 收盤→i 開盤）仍是 p[i−2]。
    成本記在成交發生的區間 i（close 版：i−1 收盤的交易記在 i）。起始部位 0。"""
    n = len(mk.dates) if end is None else int(np.searchsorted(mk.dates.values, np.datetime64(pd.Timestamp(end)), side='right'))
    if exec_mode == 'nclose':      # d 的訊號在 d+1 收盤成交＝把部位往後移一天，再用「收盤成交」的算法
        p = np.concatenate([[0.0], np.asarray(p, dtype=float)[:-1]]); exec_mode = 'close'
    elif exec_mode == 'same_close_LOOKAHEAD':
        raise ValueError('當日收盤成交＝偷看，不允許')
    assert exec_mode in ('open', 'close')
    rows = []
    for i in range(1, n):
        pc, o, c = mk.pc[i], mk.o[i], mk.c[i]
        p1 = p[i - 1]; p2 = p[i - 2] if i >= 2 else 0.0
        sp_c = side_pts(pc, slip, mult, fee_mult) * cost_mult / pc
        if exec_mode == 'close':
            gross = p1 * (c / pc - 1)
            sides = (abs(p2) + abs(p1)) if (mk.roll[i] and i >= 2) else abs(p1 - p2)
            cost = sides * sp_c
            pon, pday = p1, p1
        else:
            sp_o = side_pts(o, slip, mult, fee_mult) * cost_mult / pc
            gross = (1 + p2 * (o / pc - 1)) * (1 + p1 * (c / o - 1)) - 1
            s_roll = 2 * abs(p2) if (mk.roll[i] and i >= 2) else 0.0
            s_open = abs(p1 - p2)
            cost = s_roll * sp_c + s_open * sp_o
            sides = s_roll + s_open
            pon, pday = p2, p1
        rows.append((lev * (gross - cost), lev * gross, lev * cost, pon, pday, sides))
    return pd.DataFrame(rows, index=mk.dates[1:n], columns=['net', 'gross', 'cost', 'pos_on', 'pos_day', 'sides'])


def tstat(x):
    x = pd.Series(x, dtype=float).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float('nan')


def series_metrics(r, yearly=True):
    r = r.dropna()
    if len(r) < 5:
        return {'n_days': int(len(r))}
    eq = (1 + r).cumprod()
    yrs = len(r) / ANN
    dd = eq / eq.cummax() - 1
    tr = dd.idxmin(); pk = eq.loc[:tr].idxmax()
    out = {'n_days': int(len(r)), 'CAGR': float(eq.iloc[-1] ** (1 / yrs) - 1), 'vol': float(r.std() * math.sqrt(ANN)),
           'sharpe': float(r.mean() / r.std() * math.sqrt(ANN)) if r.std() > 0 else float('nan'),
           'maxDD': float(dd.min()), 'maxDD_peak': str(pk.date()), 'maxDD_trough': str(tr.date()),
           'worst_day': float(r.min()), 'worst_day_date': str(r.idxmin().date())}
    if yearly:
        out['yearly'] = {str(k): round(float(v), 4) for k, v in ((1 + r).groupby(r.index.year).prod() - 1).items()}
    return out


def trade_legs(pos):
    """把部位序列切成連續同向持有段，回傳 (起, 迄, 方向) 的索引清單。"""
    legs = []; start = None; cur = 0.0
    v = pos.values
    for i, x in enumerate(v):
        if x != cur:
            if cur != 0:
                legs.append((start, i - 1, cur))
            start = i; cur = x
    if cur != 0:
        legs.append((start, len(v) - 1, cur))
    return legs


def leg_stats(sim):
    """以日內部位 pos_day 切段，逐段複利淨報酬。"""
    legs = trade_legs(sim['pos_day'])
    if not legs:
        return {'n': 0}
    r = np.array([float((1 + sim['net'].iloc[a:b + 1]).prod() - 1) for a, b, _ in legs])
    ln = np.array([b - a + 1 for a, b, _ in legs])
    out = {'n': int(len(r)), 'win_rate': float((r > 0).mean()), 'mean_pct': float(r.mean() * 100), 'median_pct': float(np.median(r) * 100),
           'best_pct': float(r.max() * 100), 'worst_pct': float(r.min() * 100), 'avg_days': float(ln.mean()), 'median_days': float(np.median(ln)),
           'share_of_legs_le_3d': float((ln <= 3).mean())}
    srt = np.sort(r)[::-1]
    out['sum_log_top5_share'] = float(np.log1p(srt[:5]).sum() / np.log1p(r).sum()) if np.log1p(r).sum() > 0 else None
    return out


def alpha_beta(rs, rb):
    j = pd.concat([rs.rename('s'), rb.rename('b')], axis=1).dropna()
    b = float(np.cov(j['s'], j['b'])[0, 1] / j['b'].var())
    resid = j['s'] - b * j['b']
    a = float(resid.mean())
    se = float(resid.std(ddof=2) / math.sqrt(len(j)))
    return {'beta': b, 'alpha_ann': a * ANN, 'alpha_t': a / se if se > 0 else float('nan'), 'corr': float(j['s'].corr(j['b']))}


def alpha_hac(rs, rb, lags=10):
    """對買進持有迴歸的 alpha，Newey-West（Bartlett，lags）標準誤的 t 值。"""
    j = pd.concat([rs.rename('s'), rb.rename('b')], axis=1).dropna()
    X = np.column_stack([np.ones(len(j)), j['b'].values]); y = j['s'].values
    XtXi = np.linalg.inv(X.T @ X); beta = XtXi @ X.T @ y; e = y - X @ beta
    Xe = X * e[:, None]; S = Xe.T @ Xe
    for l in range(1, lags + 1):
        w = 1 - l / (lags + 1); G = Xe[l:].T @ Xe[:-l]; S += w * (G + G.T)
    V = XtXi @ S @ XtXi
    return {'alpha_ann': float(beta[0] * ANN), 'beta': float(beta[1]), 'alpha_t_hac': float(beta[0] / math.sqrt(V[0, 0])), 'lags': lags}


def surge_returns():
    n = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()


def boot_sharpe_diff(rs, rb, block=20, n=2000, seed=121):
    j = pd.concat([rs.rename('s'), rb.rename('b')], axis=1).dropna().values
    T = len(j); rng = np.random.default_rng(seed); nb = int(math.ceil(T / block)); out = []
    for _ in range(n):
        st = rng.integers(0, T - block + 1, nb)
        idx = (st[:, None] + np.arange(block)[None, :]).ravel()[:T]
        x = j[idx]
        sh = x.mean(0) / x.std(0) * math.sqrt(ANN)
        out.append(sh[0] - sh[1])
    q = np.percentile(out, [2.5, 50, 97.5])
    return {'p2.5': float(q[0]), 'median': float(q[1]), 'p97.5': float(q[2]), 'prob_diff_gt_0': float((np.array(out) > 0).mean()), 'block': block, 'n': n}


def rnd(o, k=4):
    if isinstance(o, dict):
        return {str(a): rnd(b, k) for a, b in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(b, k) for b in o]
    if isinstance(o, (np.floating, float)):
        o = float(o)
        return round(o, k) if math.isfinite(o) else None
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return str(o.date())
    return o
