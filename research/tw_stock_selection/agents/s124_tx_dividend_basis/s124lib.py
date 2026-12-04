#!/usr/bin/env python3
"""S124 除息季台指期逆價差換倉：共用函式（資料、指數除息點數、預估股利點、訊號、模擬、績效）。
資料（全部本機既有，不連線）：
  TX 日盤逐契約日行情：/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv（2016-10-05～2026-10-05）
  期交所原始列（成交量，只做資料檢查）：同倉庫 source_audits/official_TX_day_original_rows.csv
  加權指數收盤：research/tw_stock_selection/agents/integrate_o6/data/taiex_twii.csv
  0050 含息還原收盤：research/tw_stock_selection/raw/e50_tr_official/etf_0050_tr.csv（2015-01-05 起）
  上市除權息事件（TWT49U 封存）：research/tw_stock_selection/raw/twt49u/twse-exright
  上市日 K（收盤、發行股數）與官方殖利率表：research/tw_stock_selection/raw/tsd_extra/{daily,per_twse}
時點（決策週期＝TX 每月結算）：S＝近月契約最後交易日。
  訊號日＝S−2 收盤；執行日＝S−1 收盤（0050 與 TX 都用當日收盤；訊號到執行隔一個交易日）。
  每次持有到下一個月的 S'−1 收盤，再依 S'−2 的訊號決定續抱（換月）或換回 0050。全程不碰結算日當天的到期契約價格。
"""
import hashlib, math, glob
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path('/home/user/-')
RS = REPO / 'research/tw_stock_selection'
HERE = RS / 'agents/s124_tx_dividend_basis'
TXDIR = Path('/home/user/chijiun/tx-flow-trend-backtest')
ALLC = TXDIR / 'input/all_contracts.csv'
RAW = TXDIR / 'source_audits/official_TX_day_original_rows.csv'
TAIEX = RS / 'agents/integrate_o6/data/taiex_twii.csv'
E50 = RS / 'raw/e50_tr_official/etf_0050_tr.csv'
EXR = RS / 'raw/twt49u/twse-exright'
TSD = RS / 'raw/tsd_extra'
DIVPTS = HERE / 'div_points.csv'
ANN = 245

TRAIN = ('2016-10-01', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')

MULT = {'TX': 200, 'MTX': 50, 'TMF': 10}
TAX = 0.00002          # 期交稅／邊
FEE = 50.0             # 手續費 元／口／邊（TX＝0.25 點）
PRIMARY_SLIP = 2.0     # 點／邊
E50_BUY = 0.001425
E50_SELL = 0.001425 + 0.001
MARGIN_RATE = 0.15
MAINT_RATIO = 0.75

# 格：(用哪個契約, 門檻＝超額貼水÷加權指數)。near＝執行日的次近月（結算後即近月）；next＝再下一個月份。
GRIDS = {
    'N00': ('near', 0.000), 'N20': ('near', 0.002), 'N40': ('near', 0.004),
    'X00': ('next', 0.000), 'X20': ('next', 0.002), 'X40': ('next', 0.004),
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------- 資料
def load_allc():
    a = pd.read_csv(ALLC, encoding='utf-8-sig', parse_dates=['date'])
    return a.sort_values(['date', 'contract']).reset_index(drop=True)


def load_taiex():
    tw = pd.read_csv(TAIEX, parse_dates=['date']).sort_values('date').drop_duplicates('date')
    tw = tw[(tw['close'] > 0) & (tw['date'].dt.dayofweek < 5 + 1)]
    return tw.set_index('date')['close']


def load_e50():
    e = pd.read_csv(E50, parse_dates=['date']).sort_values('date')
    return e.set_index('date')['adj']


def load_events():
    fs = sorted(glob.glob(str(EXR / '*/*.csv.gz')))
    ev = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in fs], ignore_index=True)
    ev['date'] = pd.to_datetime(ev['date'])
    return ev


def build_div_points(start='2015-01-01', end='2026-10-31'):
    """加權指數每日「除息蒸發點數」（事後實際值）：
      點數_d ＝ 前一交易日加權收盤 × Σ_i(現金股利_i × 發行股數_i) ÷ Σ_全體(前收_i × 發行股數_i)
    全體＝上市四碼普通股（代號 [1-9]ddd、發行股數 > 0）；這是加權指數成分的近似（未剔全額交割股、新上市未滿月者）。
    現金股利：TWT49U 種類「息」＝息值；「權息」＝min(權值＋息值, 官方殖利率表前一日殖利率×前收÷100)；「權」＝0（指數會調整基期，不蒸發）。
    回傳 DataFrame(index=除息日)：pts、yld（＝pts÷前一日指數）、pts_mixed（其中來自「權息」事件的點數）、n_events。"""
    import sys
    sys.path.insert(0, str(TSD))
    from tsd_extra_load import load
    tw = load_taiex()
    ev = load_events()
    ev = ev[(ev['date'] >= start) & (ev['date'] <= end) & ev['code'].str.fullmatch(r'[1-9]\d{3}') & ev['type'].isin(['息', '權息'])].copy()
    rows = []
    for y in range(int(start[:4]), int(end[:4]) + 1):
        d = load('daily', '%d-01-01' % y if y > 2015 else '2015-01-01', '%d-12-31' % y, columns=['date', 'code', 'market', 'close', 'shares'])
        d = d[(d['market'] == 'twse') & d['code'].str.fullmatch(r'[1-9]\d{3}') & (d['shares'] > 0)]
        d['date'] = pd.to_datetime(d['date'])
        # 上一年最後一個交易日（給年初除息日用）
        if y > 2015:
            p = load('daily', '%d-12-01' % (y - 1), '%d-12-31' % (y - 1), columns=['date', 'code', 'market', 'close', 'shares'])
            p = p[(p['market'] == 'twse') & p['code'].str.fullmatch(r'[1-9]\d{3}') & (p['shares'] > 0)]
            p['date'] = pd.to_datetime(p['date'])
            d = pd.concat([p[p['date'] == p['date'].max()], d], ignore_index=True)
        pr = load('per_twse', '%d-12-01' % (y - 1), '%d-12-31' % y, columns=['date', 'code', 'yield_pct'])
        pr['date'] = pd.to_datetime(pr['date'])
        dates = sorted(d['date'].unique())
        prev = {dates[i]: dates[i - 1] for i in range(1, len(dates))}
        d['cap'] = d['close'] * d['shares']
        tot = d.groupby('date')['cap'].sum()
        sh = d.set_index(['date', 'code'])['shares']
        yl = pr.set_index(['date', 'code'])['yield_pct'] if len(pr) else pd.Series(dtype=float)
        evy = ev[ev['date'].dt.year == y]
        for dt, g in evy.groupby('date'):
            if dt not in prev or prev[dt] not in tw.index:
                continue
            pd_ = prev[dt]
            num = 0.0; num_mixed = 0.0; n = 0
            for r in g.itertuples():
                s = sh.get((pd_, r.code), np.nan)
                if not (s > 0):
                    continue
                if r.type == '息':
                    c = r.value
                else:
                    yv = yl.get((pd_, r.code), np.nan) if len(yl) else np.nan
                    c = min(r.value, round(float(yv), 2) * r.prev_close / 100.0) if yv == yv else 0.0
                    num_mixed += c * s
                num += c * s; n += 1
            idx = float(tw[pd_])
            rows.append({'date': dt, 'pts': idx * num / tot[pd_], 'yld': num / tot[pd_], 'pts_mixed': idx * num_mixed / tot[pd_], 'n_events': n,
                         'prev_index': idx, 'tot_cap_trn': tot[pd_] / 1e12})
        del d, pr, sh, yl
    return pd.DataFrame(rows).set_index('date').sort_index()


def load_div_points():
    return pd.read_csv(DIVPTS, parse_dates=['date']).set_index('date')


# ---------------------------------------------------------------- 結算日與預估股利點
def third_wed_expiry(year, month, cal):
    """規則結算日：該月第三個週三；不是交易日就順延到下一個交易日。cal＝交易日 DatetimeIndex。"""
    d = pd.Timestamp(year, month, 1)
    d += pd.Timedelta(days=(2 - d.dayofweek) % 7 + 14)
    i = cal.searchsorted(d)
    return cal[i] if i < len(cal) else None


def contract_expiries(allc):
    """資料中各契約最後交易日；最後一筆就是資料末日的視為未到期（NaT）。"""
    ld = allc.groupby('contract')['date'].max()
    return ld.where(ld < allc['date'].max(), pd.NaT)


def est_div_points(divp, cal, t, contract, exp_c, index_t):
    """訊號日 t 對契約 contract（預定結算日 exp_c，交易所行事曆事前公開）的預估除息點數——純歷史估法：
      去年同月份契約的結算日 E'（第三個週三規則＋去年實際交易日曆），取去年 (E' − n 日曆天, E'] 內實際除息的殖利率合計，n＝exp_c − t 的日曆天數；
      主估法（判定用）＝去年該窗口實際除息點數合計，原樣不縮放（假設今年同一段蒸發的點數與去年相同）；
      另回傳敏感度估法＝訊號日加權收盤 × 去年該窗口的殖利率合計（假設現金殖利率與去年相同），只報告、不判定。
    只用 t 之前已實現的資料（去年窗口終點 E' < t 恆成立）。"""
    y, m = int(contract[2:6]) - 1, int(contract[6:8])
    e_prev = third_wed_expiry(y, m, cal)
    n = (exp_c - t).days
    lo = e_prev - pd.Timedelta(days=n)
    assert e_prev < t
    w = divp[(divp.index > lo) & (divp.index <= e_prev)]
    return float(w['pts'].sum()), float(index_t * w['yld'].sum()), e_prev, lo


def planned_expiry(contract, cal_all):
    """契約預定結算日：資料內已到期的用實際最後交易日（與規則 120/120 相符，S123）；否則用規則（需未來交易日曆，取 0050 序列的日曆）。"""
    return third_wed_expiry(int(contract[2:6]), int(contract[6:8]), cal_all)


# ---------------------------------------------------------------- 決策週期
def cycles(allc, tw, divp, cal_all, est_mode='points'):
    """每個月一個決策週期。回傳 list of dict：S（結算日）、sig（S−2）、exe（S−1）、near／next 契約與其訊號日收盤、預估點數、超額貼水。"""
    cal = pd.DatetimeIndex(sorted(allc['date'].unique()))
    exp = contract_expiries(allc)
    px = allc.set_index(['contract', 'date'])['close']
    out = []
    for c, S in exp.dropna().sort_values().items():
        i = cal.get_loc(S)
        if i < 2:
            continue
        sig, exe = cal[i - 2], cal[i - 1]
        later = sorted(k for k in allc.loc[allc['date'] == sig, 'contract'] if k > c)
        ym = lambda k, n: (pd.Period(k[2:6] + '-' + k[6:8], 'M') + n).strftime('TX%Y%m')
        row = {'expiring': c, 'S': S, 'sig': sig, 'exe': exe, 'index_sig': float(tw[sig])}
        for name, n in (('near', 1), ('next', 2)):
            k = ym(c, n)
            if k not in later:
                row[name] = None
                continue
            e_k = planned_expiry(k, cal_all)
            f = float(px[(k, sig)])
            est, est_y, e_prev, lo = est_div_points(divp, cal_all, sig, k, e_k, row['index_sig'])
            if est_mode == 'yield':
                est = est_y
            basis = row['index_sig'] - f
            real = divp[(divp.index > sig) & (divp.index <= e_k)]['pts'].sum() if e_k <= divp.index.max() else None   # 事後實際（只做檢查，不進訊號）
            row[name] = {'contract': k, 'expiry': e_k, 'fut_sig': f, 'basis': basis, 'est_div': est, 'excess': basis - est,
                         'excess_pct': (basis - est) / row['index_sig'], 'ly_window': (lo, e_prev), 'realized_div_expost': real}
        out.append(row)
    return out


# ---------------------------------------------------------------- 模擬
def side_pts(price, slip, mult=200):
    return TAX * price + FEE / mult + slip


def simulate(allc, e50, cyc, grid, lo, hi, slip=PRIMARY_SLIP, cost_mult=1.0, mult=200, rf=0.0, e50_cost_mult=None):
    """在 [lo, hi] 內模擬（期初、期末都視為持有 0050；期末若在 TX 就以最後一日收盤結清回 0050 並計成本）。
    回傳逐日 DataFrame：r_strat、r_bench、in_tx（當日報酬來自 TX）、cost（當日扣的成本，占淨值比）；以及逐筆換倉紀錄。
    現金利息 rf：在 TX 期間對（1 − 保證金 15%）的現金按日曆天計息（主設定 0）。"""
    which, thr = GRIDS[grid] if isinstance(grid, str) else grid
    ecm = cost_mult if e50_cost_mult is None else e50_cost_mult
    px = allc.set_index(['contract', 'date'])['close']
    cal = pd.DatetimeIndex(sorted(allc['date'].unique()))
    cal = cal[(cal >= pd.Timestamp(lo)) & (cal <= pd.Timestamp(hi))]
    cal = cal[cal.isin(e50.index)]
    rb = (e50 / e50.shift(1) - 1).reindex(cal)
    dec = {}
    for c in cyc:
        if not (cal[0] <= c['sig'] and c['exe'] <= cal[-1]):
            continue
        j = cal.searchsorted(c['exe'])      # 執行日 0050 沒交易（2025-06 分割停牌）就順延到 0050 下一個交易日
        dec[cal[j]] = c
    held = None       # 目前持有的契約
    rows, trades, cur = [], [], None
    for i, d in enumerate(cal):
        r = np.nan; cost = 0.0; intx = False
        if i > 0:
            if held is None:
                r = rb[d]
            else:
                p0, p1 = px.get((held, cal[i - 1]), np.nan), px.get((held, d), np.nan)
                r = p1 / p0 - 1 + rf * (1 - MARGIN_RATE) * (d - cal[i - 1]).days / 365.0
                intx = True
        last = (i == len(cal) - 1)
        if d in dec or (last and held is not None):
            c = dec.get(d)
            want = None
            if c is not None and not last and c[which] is not None and c[which]['excess_pct'] > thr:   # 該月份契約未掛牌＝無訊號＝持有 0050
                want = c[which]['contract']
            if held is None and want is not None:           # 0050 → TX
                cost += E50_SELL * ecm + side_pts(px[(want, d)], slip, mult) * cost_mult / px[(want, d)]
                cur = {'entry': d, 'contracts': [want], 'sig_excess_pct': c[which]['excess_pct'], 'rolls': 0}
                held = want
            elif held is not None and want is None:         # TX → 0050
                cost += side_pts(px[(held, d)], slip, mult) * cost_mult / px[(held, d)] + E50_BUY * ecm
                cur['exit'] = d; trades.append(cur); cur = None
                held = None
            elif held is not None and want is not None and want != held:   # 換月
                cost += (side_pts(px[(held, d)], slip, mult) + side_pts(px[(want, d)], slip, mult)) * cost_mult / px[(held, d)]
                cur['contracts'].append(want); cur['rolls'] += 1
                held = want
        rows.append({'date': d, 'r_gross': r, 'cost': cost, 'in_tx': intx, 'r_bench': rb[d] if i > 0 else np.nan, 'held_after': held})
    df = pd.DataFrame(rows).set_index('date')
    df['r_strat'] = (1 + df['r_gross'].fillna(0)) * (1 - df['cost']) - 1
    df.loc[df.index[0], ['r_strat', 'r_bench']] = [-(df['cost'].iloc[0]), 0.0]
    df['ex'] = df['r_strat'] - df['r_bench']
    # 換倉期間＝當日報酬來自 TX，或當日有換倉成本
    df['sw'] = df['in_tx'] | (df['cost'] > 0)
    return df, trades


# ---------------------------------------------------------------- 績效
def tstat(x):
    x = pd.Series(x, dtype=float).dropna()
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float('nan')


def perf(r):
    r = r.dropna()
    eq = (1 + r).cumprod()
    yrs = len(r) / ANN
    dd = eq / eq.cummax() - 1
    return {'n_days': int(len(r)), 'CAGR': float(eq.iloc[-1] ** (1 / yrs) - 1), 'total': float(eq.iloc[-1] - 1), 'vol': float(r.std() * math.sqrt(ANN)),
            'sharpe': float(r.mean() / r.std() * math.sqrt(ANN)) if r.std() > 0 else float('nan'),
            'maxDD': float(dd.min()), 'maxDD_peak': str(eq.loc[:dd.idxmin()].idxmax().date()), 'maxDD_trough': str(dd.idxmin().date())}


def summarize(df, trades):
    s, b = perf(df['r_strat']), perf(df['r_bench'])
    sw = df[df['sw']]
    yr_s = (1 + df['r_strat']).groupby(df.index.year).prod() - 1
    yr_b = (1 + df['r_bench']).groupby(df.index.year).prod() - 1
    yr = {str(y): {'strat': float(yr_s[y]), 'bench': float(yr_b[y]), 'excess': float(yr_s[y] - yr_b[y]),
                   'tx_days': int(df['in_tx'][df.index.year == y].sum())} for y in yr_s.index}
    return {'strat': s, 'bench_0050': b, 'ann_excess': s['CAGR'] - b['CAGR'],
            'n_switch_in': len(trades), 'n_rolls': int(sum(t['rolls'] for t in trades)), 'tx_days': int(df['in_tx'].sum()),
            'tx_day_share': float(df['in_tx'].mean()), 'sw_days': int(len(sw)),
            'sw_mean_daily_ex_bp': float(sw['ex'].mean() * 1e4) if len(sw) else None, 'sw_t': tstat(sw['ex']) if len(sw) else None,
            'sw_sum_ex': float(sw['ex'].sum()) if len(sw) else 0.0, 'total_cost': float(df['cost'].sum()),
            'yearly': yr, 'years_positive': int(sum(v['excess'] > 0 for v in yr.values())), 'n_years': len(yr)}


def margin_risk(df, allc, trades, fund_mult=1.0):
    """追繳風險：每次進場（與換月）後，期貨帳戶放 fund_mult × 原始保證金（名目 15%），其餘現金在外。
    同一契約持有期間，收盤累計虧損（相對進場／上次補足後的價位）超過（fund_mult − 0.75）× 15% 名目就算一次追繳，補回到 fund_mult × 原始。
    名目以進場價計；只看日收盤（不含盤中、夜盤）。"""
    px = allc.set_index(['contract', 'date'])['close']
    calls = []; worst_day = 0.0; worst_cum = 0.0
    for t in trades:
        days = df.loc[t['entry']:t.get('exit', df.index[-1])]
        held = None; ref = None
        for d, row in days.iterrows():
            if held is not None:
                p = px.get((held, d), np.nan)
                loss = (ref - p) / ref
                worst_cum = max(worst_cum, loss)
                dr = row['r_gross'] if row['in_tx'] else 0.0
                worst_day = min(worst_day, dr)
                if loss > (fund_mult - MAINT_RATIO) * MARGIN_RATE:
                    calls.append(str(d.date())); ref = p
            if row['held_after'] != held:
                held = row['held_after']; ref = px.get((held, d), np.nan) if held else None
    return {'fund_mult': fund_mult, 'n_calls': len(calls), 'call_dates': calls, 'worst_tx_day': float(worst_day), 'worst_cum_loss_same_contract': float(worst_cum)}


def rnd(o, k=5):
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
