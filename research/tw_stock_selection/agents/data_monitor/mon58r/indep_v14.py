#!/usr/bin/env python3
"""MON-58R：以 MON-58 獨立實作（mon58/indep_lib.py，不 import benchlib）重算 BENCH-01 v1.4 示範輸出 out/bench_daily.csv、metrics；
rf 依 v1.4（D-019 G13）改為「t−1 日所屬月份的前一個月」牌告（牌告最後月之後沿用最後值）。同時與 v1.3 示範輸出（git 物件，唯讀）比較變化是否合理。
用法：python3 -I -B indep_v14.py <research/tw_stock_selection 根（唯讀）> <輸出 json>"""
import sys, json, math, subprocess, importlib.util, io, hashlib
from pathlib import Path
TS = Path(sys.argv[1]).resolve()
sp = importlib.util.spec_from_file_location('indep_lib', str(TS / 'agents/data_monitor/mon58/indep_lib.py'))
I = importlib.util.module_from_spec(sp); sp.loader.exec_module(I)
import numpy as np, pandas as pd


def rf_prev_month(cal, rate):
    """v1.4：R＝(t−1 所屬月份 − 1 個月) 的牌告；超過最後月沿用 ≤ 該月最後一個。"""
    keys = sorted(rate); out = np.zeros(len(cal))
    for i in range(1, len(cal)):
        p = cal[i - 1]; y, m = p.year, p.month - 1
        if m == 0:
            y, m = y - 1, 12
        k = (y, m)
        R = rate[k] if k in rate else rate[[x for x in keys if x <= k][-1]]
        out[i] = (1 + R) ** ((cal[i] - cal[i - 1]).days / 365.0) - 1
    return out


D = I.load(); cal = D['cal']
t0 = int(np.where(cal == pd.Timestamp('2007-12-31'))[0][0]); base = cal[t0]
ref14 = pd.read_csv(TS / 'benchmark/out/bench_daily.csv', parse_dates=['date']).set_index('date')
raw13 = subprocess.run(['git', 'show', 'ad2b8ac7:research/tw_stock_selection/benchmark/out/bench_daily.csv'], cwd=TS, capture_output=True).stdout
ref13 = pd.read_csv(io.BytesIO(raw13), parse_dates=['date']).set_index('date')
out = dict(v13_bench_daily_sha256=hashlib.sha256(raw13).hexdigest(), v14_bench_daily_sha256=hashlib.sha256((TS / 'benchmark/out/bench_daily.csv').read_bytes()).hexdigest())


def build(rf):
    m = {'rf': pd.Series(rf, index=cal).iloc[t0 + 1:], 'B0050': I.b0050(D, rf, t0)[0]}
    for s in (10, 15, 20):
        r, x = I.bvol(D, rf, s / 100, t0); m[f'BVOL{s}'] = r; m[f'x_BVOL{s}'] = x.iloc[1:]
    return m


def stats(r, rf):
    n = (1 + r).prod(); y = (r.index[-1] - base).days / 365.25; ex = r - rf
    nav = (1 + r).cumprod()
    return dict(cagr=n ** (1 / y) - 1, vol=r.std() * math.sqrt(252), sharpe=ex.mean() / ex.std() * math.sqrt(252), mdd=float((nav / nav.cummax() - 1).min()))


m14 = build(rf_prev_month(cal, D['rate'])); m13 = build(I.rf_series(cal, D['rate']))
cmp = {}
for k, v in m14.items():
    a = v.reindex(ref14.index)
    cmp[k] = dict(same_index=bool(v.index.equals(ref14.index)), max_abs_diff_vs_v14_csv=float((a - ref14[k]).abs().max()),
                  max_abs_diff_vs_v13_csv_using_v13_rf=float((m13[k].reindex(ref13.index) - ref13[k]).abs().max()))
out['series_check'] = cmp
met = {}
for k in ('B0050', 'BVOL10', 'BVOL15', 'BVOL20'):
    a, b = stats(m14[k], m14['rf']), stats(m13[k], m13['rf'])
    met[k] = dict(v14=a, v13=b, delta_pp={x: (a[x] - b[x]) * (100 if x != 'sharpe' else 1) for x in a})
cash14 = (1 + m14['rf']).prod() ** (365.25 / (m14['rf'].index[-1] - base).days) - 1
cash13 = (1 + m13['rf']).prod() ** (365.25 / (m13['rf'].index[-1] - base).days) - 1
met['CASH'] = dict(v14=cash14, v13=cash13, delta_pp=(cash14 - cash13) * 100)
out['metrics'] = met
mj = json.load(open(TS / 'benchmark/out/metrics.json'))
out['metrics_json_v14_reported'] = {k: {x: mj[k][x] for x in ('cagr', 'vol', 'sharpe', 'mdd_daily') if x in mj.get(k, {})} for k in ('B0050', 'BVOL10', 'BVOL15', 'BVOL20', 'CASH_rf') if k in mj}
# rf 差的來源：按年彙總（v1.4−v1.3，年化 pp），月中調息期間前一月牌告應落後一個月
d = (m14['rf'] - m13['rf'])
out['rf_diff_by_year_sum_pp'] = {int(y): float(v * 100) for y, v in d.groupby(d.index.year).sum().items() if abs(v) > 1e-9}
# 牌告變動月份（v1.4 應在變動月的下一個月才反映）
rt = pd.Series({pd.Period(year=y, month=m, freq='M'): v for (y, m), v in D['rate'].items()}).sort_index()
chg = rt[rt.diff().abs() > 1e-12]
out['rate_change_months_2008on'] = [str(p) for p in chg.index if p.year >= 2008]
lag_ok = []
for p in chg.index:
    if p.year < 2008 or p.year > 2025:
        continue
    nxt = p + 1
    day = cal[(cal.to_period('M') == nxt)]
    if len(day) < 2:
        continue
    i = cal.get_loc(day[1]); dd = (cal[i] - cal[i - 1]).days
    r14 = (1 + m14['rf'].loc[cal[i]]) ** (365.0 / dd) - 1
    lag_ok.append(abs(r14 - rt[p]) < 1e-9)
out['v14_rf_uses_prev_month_on_all_change_months'] = bool(all(lag_ok)) and len(lag_ok) > 0
out['n_change_months_checked'] = len(lag_ok)
json.dump(out, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1, default=float)
print(json.dumps(out, ensure_ascii=False, indent=1, default=float))
