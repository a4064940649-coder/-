#!/usr/bin/env python3
"""MON-03 監控員獨立重算（不 import ls119lib／s119lib／longlib）。只照 PREREG.txt 文字規則寫。
期交所原始價格只在記憶體；輸出只有百分比指標與逐日報酬差的統計，不寫任何價格或淨值序列。
用法：python3 -I -B recalc.py  → monitor/recalc_out.json
"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
AG = RS / 'agents'
OUT = AG / 'long_s119/monitor/recalc_out.json'
MULT = 200.0; TAX = 0.00002; FEE = 50.0
ANN = 245

# ---- 資料 ----
tx = pd.read_csv(RS / 'raw/ext_taifex/tables/fut_daily_TX.csv.gz', dtype={'expiry': str},
                 usecols=['date', 'expiry', 'session', 'is_spread', 'open', 'close', 'settle'])
tx = tx[(tx.session == 'regular') & (tx.is_spread == 0) & (tx.expiry.str.fullmatch(r'\d{6}'))].copy()
tx['date'] = pd.to_datetime(tx['date'])
lastday = tx.groupby('expiry')['date'].max()          # 最後交易日＝最後一筆日盤資料日（用截斷前全資料）
tx = tx[(tx.date >= '2007-01-01') & (tx.date <= '2026-10-22')]
tw = pd.read_csv(AG / 'integrate_o6/data/taiex_twii.csv', parse_dates=['date']).drop_duplicates('date')
tw = tw[(tw.close > 0) & (tw.date >= '2007-01-01') & (tw.date <= '2026-10-22')].set_index('date').sort_index()
cal = pd.DatetimeIndex(sorted(set(tw.index) & set(tx.date)))
twc = tw.loc[cal, 'close']
sig = (twc > twc.rolling(20).mean()).astype(float)    # 含當日 20 日均線，相等＝未站上
C = tx.pivot(index='date', columns='expiry', values='close').reindex(cal)
O = tx.pivot(index='date', columns='expiry', values='open').reindex(cal)
exps = lastday.sort_index()

def held(d):  # 最後交易日嚴格晚於 d 的最近月份
    e = exps[exps > d]
    return e.index[0]

H = pd.Series([held(d) for d in cal], index=cal)  # H[t]＝t 日報酬所用契約（t 不是它的最後交易日）

def cost_side(p, slip, mult=1.0):
    return mult * (TAX + FEE / (MULT * p) + slip / p)

def simulate(mode, slip=2.0, cmult=1.0, bh=False, start='2008-01-02'):
    """回傳 2008-01-03 起的日報酬（×1）。mode: close / open_tx / open_chart"""
    i0 = cal.get_loc(pd.Timestamp(start))
    r = pd.Series(0.0, index=cal[i0 + 1:])
    if bh:
        s = pd.Series(1.0, index=cal)
    else:
        s = sig
    # 部位：close：t-1 收盤到 t 收盤持有 s[t-1]
    # open_tx：t-1 收盤→t 開盤 s[t-2]，t 開盤→t 收盤 s[t-1]
    sw = pd.Timestamp('2015-01-05')
    prev_pos_close = 0.0  # 前一日收盤後持有部位
    for j in range(i0 + 1, len(cal)):
        t, tp = cal[j], cal[j - 1]
        c = H[t]                         # t-1 收盤持有的契約（t-1 收盤若需換月已換）
        cprev = H[tp]
        cst = 0.0
        if mode == 'close' or bh or (mode == 'open_chart' and t < sw):
            # 收盤成交：t-1 收盤決定部位
            if mode == 'open_chart' and not bh:
                tgt = s.iloc[j - 2] if j - 2 >= i0 else 0.0   # 訊號 d → d+1 收盤成交；起始部位 0（2008-01-02 訊號才是第一筆）
            else:
                tgt = s.iloc[j - 1]
            # t-1 收盤的交易：舊部位 prev_pos_close（契約 cprev）→ 新部位 tgt（契約 c）
            p_old = C.at[tp, cprev]; p_new = C.at[tp, c]
            if c != cprev:
                cst += prev_pos_close * cost_side(p_old, slip, cmult) + tgt * cost_side(p_new, slip, cmult)
            else:
                cst += abs(tgt - prev_pos_close) * cost_side(p_new, slip, cmult)
            g = tgt * (C.at[t, c] / C.at[tp, c] - 1)
            prev_pos_close = tgt
        else:
            # 開盤成交：t-1 收盤只做換月；t 開盤換到 s[t-1]
            p_old = C.at[tp, cprev]; p_new = C.at[tp, c]
            if c != cprev:
                cst += prev_pos_close * (cost_side(p_old, slip, cmult) + cost_side(p_new, slip, cmult))
            a = prev_pos_close; b = s.iloc[j - 1]
            o = O.at[t, c]
            cst += abs(b - a) * cost_side(o, slip, cmult)
            g = (1 + a * (o / C.at[tp, c] - 1)) * (1 + b * (C.at[t, c] / o - 1)) - 1
            prev_pos_close = b
        r.at[t] = g - cst
    return r

def metrics(r, a, b):
    x = r[(r.index >= pd.Timestamp(a)) & (r.index <= pd.Timestamp(b))]
    nav = (1 + x).cumprod()
    n = len(x)
    cagr = nav.iloc[-1] ** (ANN / n) - 1
    sh = x.mean() / x.std(ddof=1) * math.sqrt(ANN) if x.std() > 0 else 0.0
    nav0 = pd.concat([pd.Series([1.0]), nav.reset_index(drop=True)])
    mdd = (nav0 / nav0.cummax() - 1).min()
    return dict(CAGR=round(cagr * 100, 3), sharpe=round(sh, 3), MDD=round(mdd * 100, 3))

PER = {'P1': ('2008-01-01', '2018-12-31'), 'P2': ('2019-01-01', '2026-10-31'),
       'P3': ('2008-01-01', '2015-06-30'), 'FULL': ('2008-01-01', '2026-10-31')}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07~2025-04': ('2024-07-01', '2025-04-30')}

def bear_dd(r, a, b):
    x = r[(r.index >= pd.Timestamp(a)) & (r.index <= pd.Timestamp(b))]
    nav = pd.concat([pd.Series([1.0]), (1 + x).cumprod().reset_index(drop=True)])
    return round(((nav / nav.cummax()) - 1).min() * 100, 2)

def bear_dd_ex(r, a, b):  # longlib 口徑：段內淨值峰到谷，不含段前一天（＝不含段內第一天的報酬）
    x = r[(r.index >= pd.Timestamp(a)) & (r.index <= pd.Timestamp(b))].iloc[1:]
    nav = pd.concat([pd.Series([1.0]), (1 + x).cumprod().reset_index(drop=True)])
    return round(((nav / nav.cummax()) - 1).min() * 100, 2)

# ---- 跑 ----
if __name__ == '__main__':
    mine = {}
    mine['close'] = simulate('close'); mine['open_chart'] = simulate('open_chart'); mine['open_tx'] = simulate('open_tx')
    mine['TXBH'] = simulate('close', bh=True)
    mine['close_x2'] = simulate('close', cmult=2.0); mine['open_chart_x2'] = simulate('open_chart', cmult=2.0); mine['TXBH_x2'] = simulate('close', bh=True, cmult=2.0)
    for k in ['close', 'open_chart', 'open_tx']:
        mine[k + '_x1.5'] = 1.5 * mine[k]

    nav = pd.read_csv(AG / 'long_s119/nav_long_s119.csv.gz', parse_dates=['date']).set_index('date')
    colmap = {'close': 'S119_close_strict', 'open_chart': 'S119_open_chart_strict', 'open_tx': 'S119_open_tx_strict', 'TXBH': 'TXBH_strict',
              'close_x2': 'S119_close_x2', 'open_chart_x2': 'S119_open_chart_x2', 'TXBH_x2': 'TXBH_x2',
              'close_x1.5': 'S119_close_x1.5_strict', 'open_chart_x1.5': 'S119_open_chart_x1.5_strict', 'open_tx_x1.5': 'S119_open_tx_x1.5_strict'}
    out = {'note': '只含百分比指標與日報酬差統計；無價格', 'series': {}}
    for k, col in colmap.items():
        theirs = nav[col].pct_change().dropna()
        m = mine[k]
        idx = m.index.intersection(theirs.index)
        d = (m.loc[idx] - theirs.loc[idx]).abs()
        e = {'n_days': len(idx), 'max_abs_daily_ret_diff': float(d.max()), 'days_diff_gt_1e-6': int((d > 1e-6).sum()),
             'periods': {}, 'bears': {}}
        for p, (a, b) in PER.items():
            mm, tt = metrics(m, a, b), metrics(theirs, a, b)
            e['periods'][p] = {'mine': mm, 'theirs': tt, 'diff_pp': {x: round(mm[x] - tt[x], 3) for x in mm}}
        for p, (a, b) in BEARS.items():
            e['bears'][p] = {'mine_incl_day1': bear_dd(m, a, b), 'mine_longlib': bear_dd_ex(m, a, b), 'theirs_nav_longlib': bear_dd_ex(theirs, a, b)}
        out['series'][k] = e
    # 位置欄比對（部位不是價格，可寫）
    pos_cmp = {}
    for k, col in [('close', 'pos_overnight_close')]:
        pass
    out['position_check'] = {
        # 研究員 pos_overnight_close 在 t 列＝t-1 收盤到 t 的部位，所以和 sig.shift(1) 比
        'close_sig_lag1_vs_pos_overnight_close_mismatch_days_after_2008-01-02': int((sig.shift(1).reindex(nav.index).iloc[1:] != nav['pos_overnight_close'].iloc[1:]).sum()),
        'in_market_frac_P1_close': round(float(sig.reindex(nav.index)[(nav.index >= '2008-01-01') & (nav.index <= '2018-12-31')].mean()), 4)}
    # 換月次數
    rolls = (H != H.shift(1)).loc['2008-01-03':].sum()
    out['rolls_since_2008'] = int(rolls)
    out['calendar_days_2008_on'] = int(((cal >= '2008-01-02')).sum())
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for k, e in out['series'].items():
        print(k, 'maxdiff', e['max_abs_daily_ret_diff'], 'n>1e-6', e['days_diff_gt_1e-6'])
        for p, v in e['periods'].items():
            print('   ', p, v['mine'], v['diff_pp'])
    print(out['position_check'], out['rolls_since_2008'], out['calendar_days_2008_on'])
