#!/usr/bin/env python3
"""S119 台指期均線趨勢濾網：共用函式（資料、訊號、逐日模擬、成本、績效）。
資料（全部本機既有，不抓外部）：
  TX 日盤逐契約日行情：/home/user/chijiun/tx-flow-trend-backtest/input/{prices,all_contracts}.csv（2016-10-05～2026-10-05）
  加權指數（訊號、1999～2016 長歷史描述）：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv（價格指數，不含息）
  SURGE 現行正式策略日淨值：xq_scripts/site/navs_official.csv.gz 的 'E0|W10_70'（只算相關與組合描述）
訊號：交易日 d 的加權指數收盤（13:30）> 含當日的 L 日簡單均線 → 目標部位 +1；否則 0（LF 版）或 −1（LS 版）。相等視為未站上。
成交（兩種都算）：
  close：訊號日 d 的 TX 日盤收盤（13:45，晚於加權收盤 15 分鐘）成交。
  open ：次一交易日 d+1 的 TX 日盤開盤（08:45）成交（＝只用前一日收盤的訊號）。
契約與換月：區間（d−1 收盤 → d 收盤）持有的契約 H(d)＝「最後交易日嚴格晚於 d」的最近月份契約；
  也就是在最後交易日（結算日）的前一個交易日收盤換到次月，不持有到期契約進入結算日，損益一律同一契約計算。
  換月兩腿各收一邊成本（賣舊＋買新）。
曝險：名目＝淨值 × 1（每日重設、口數不取整），空手現金 0 利率。槓桿版＝名目 × k（每日重設，重設成本不計）。
"""
import hashlib, math
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
TXDIR = Path('/home/user/chijiun/tx-flow-trend-backtest')
TAIEX = REPO / 'research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv'
NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
ANN = 245

TRAIN = ('2016-10-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
LONG = ('1999-01-01', '2016-09-30')

MULT = {'TX': 200, 'MTX': 50, 'TMF': 10}
TAX = 0.00002
FEE = 50.0
PRIMARY_SLIP = 2.0
LEV_CAP = 1.5
MARGIN_IM = 0.15      # 原始保證金占名目（假設，本機沒有期交所保證金表；沿用 S103／S114／S117）
MARGIN_MM = 0.75      # 維持保證金＝原始 × 0.75（假設）

GRIDS = {  # 名稱: (均線天數, 跌破時部位)
    'G1_MA20_LF': (20, 0), 'G2_MA50_LF': (50, 0), 'G3_MA100_LF': (100, 0),
    'G4_MA20_LS': (20, -1), 'G5_MA100_LS': (100, -1),
}
EXECS = ('close', 'open')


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


def target_pos(close, L, below):
    """close：加權收盤序列。回傳每個交易日收盤後的目標部位（只用到當日及以前的收盤）。暖機不足＝0。"""
    ma = close.rolling(L).mean()
    above = close > ma
    p = pd.Series(np.where(above, 1.0, float(below)), index=close.index)
    p[ma.isna()] = 0.0
    return p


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


def surge_returns():
    n = pd.read_csv(NAV, index_col=0, parse_dates=True)[SURGE_COL].dropna()
    return n.pct_change().dropna()


def boot_sharpe_diff(rs, rb, block=20, n=2000, seed=119):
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
