"""MON-12 引擎層獨立核對（不 import run_long_s8.py；只用 LONG-TOOL 引擎 longtool.py，自己寫上限掛勾與 K3 檢查）。
1. 不掛勾 T.run() 對 long_base_v3 基底與 nav_main 的 W10_70（C1）。
2. 自寫上限 0.06／0.08／0.10／0.12：與 nav_main C06／C08、與原版（C10、C12）比對；綁到次數。
3. 自寫 K3：股數 × 開盤 ≤ cap × 前一天收盤淨值 ＋ 1（主跑 4 格＋2 條抽查路徑），另記 cost 超過上限的筆數。
4. T.run(sat_w=0.6) 對 nav_main S60。
5. B2 抽查：C06 主跑 12 筆買進的開盤價與原始日 K（raw/pre2015 asoul、raw/tsd_extra/daily）比對。
用法：python3 -I -B m12_engine_check.py（一份面板，約 1.3GB）"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd

MON = Path(__file__).resolve().parent
D = MON.parent
AG = D.parent
ROOT = AG.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402

P, U = T.panel(); T0 = int(P.t0)
nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
npth = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
base = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True)
out = {}


def capper(cap):
    st = dict(calls=0, bind=0)

    def f(c):
        lim = cap * float(c.nav_hist[-1])
        st['calls'] += 1
        st['bind'] += int(c.u > lim)
        return min(c.u, lim)
    return f, st


def ndiff(nav, ref):
    a = nav.round(2).to_numpy(); b = ref.round(2).to_numpy()
    return int((np.abs(a - b) > 0.0051).sum())


def k3(r, cap):
    nv = r.nav.to_numpy(); tr = r.trades
    et = tr['ent_t'].to_numpy().astype(int)
    prev = nv[et - 1 - T0]
    op = np.array([P.O[t, P.ci[str(c)]] for t, c in zip(et, tr['code'])], float)
    sx = tr['shares'].to_numpy(float) * op
    lim = cap * prev
    return dict(n=int(len(tr)), viol=int((sx > lim + 1).sum()), max_ratio=float((sx / lim).max()),
                cost_over=int((tr['cost'].to_numpy() > lim + 1).sum()), cost_over_max=float((tr['cost'].to_numpy() - lim).max()))


r0 = T.run()
out['C1_base_navC_days_diff'] = ndiff(r0.nav, base['navC'])
out['C1_navmain_W10_70_days_diff'] = ndiff(r0.nav, nm['W10_70|v3_strict'])
out['C1_final'] = round(float(r0.nav.iloc[-1]), 2)
out['W10_70_ntrades'] = int(len(r0.trades))
for cap, col in ((0.06, 'C06'), (0.08, 'C08'), (0.05, 'C05'), (0.04, 'C04'), (0.10, None), (0.12, None)):
    f, st = capper(cap)
    r = T.run(size=f)
    ref = nm[f'{col}|v3_strict'] if col else nm['W10_70|v3_strict']
    o = dict(days_diff_vs_ref=ndiff(r.nav, ref), bitwise_vs_base=bool(np.array_equal(r.nav.to_numpy(), r0.nav.to_numpy())),
             calls=st['calls'], bind=st['bind'], hook_warn=dict(r.hook_warning_counts), k3=k3(r, cap),
             blk_lot=r.stats.get('blk_lot'), n_buy=r.stats.get('n_buy'))
    if col == 'C06':
        tr = r.trades.reset_index(drop=True)
        samp = tr.iloc[np.linspace(0, len(tr) - 1, 12).astype(int)]
        out['_c06_sample'] = [dict(date=str(P.IDX[int(t)].date()), code=str(c), panel_open=float(P.O[int(t), P.ci[str(c)]]), shares=int(s))
                              for t, c, s in zip(samp['ent_t'], samp['code'], samp['shares'])]
    out[f'cap{int(round(cap * 100)):02d}'] = o
    del r
# 兩條路徑抽查
for cap, col, s, capital in ((0.06, 'C06', 0, 6e5), (0.04, 'C04', 3, 2e6)):
    f, st = capper(cap)
    r = T.run(size=f, shift=s, capital=capital)
    key = f'{col}|{int(capital / 1e4)}萬|+{s}'
    out[f'path_{key}'] = dict(days_diff=ndiff(r.nav, npth[key]), k3=k3(r, cap), bind=st['bind'], calls=st['calls'])
    del r
r = T.run(sat_w=0.6)
out['S60_days_diff_vs_navmain'] = ndiff(r.nav, nm['S60|v3_strict'])
out['S60_days_diff_vs_W10_70'] = ndiff(r.nav, nm['W10_70|v3_strict'])
del r
r = T.run(sat_w=0.6, shift=2, capital=1.5e6)
out['S60_path_150萬|+2_days_diff'] = ndiff(r.nav, npth['S60|150萬|+2'])
del r

# B2：原始日 K 比對
asoul = None
rows = []
for x in out['_c06_sample']:
    d = x['date']
    if d < '2015-07-01':
        if asoul is None:
            asoul = pd.read_csv(ROOT / 'raw' / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'open'], dtype={'code': str})
        m = asoul[(asoul['date'] == d) & (asoul['code'] == x['code'])]
        raw = float(m['open'].iloc[0]) if len(m) else None; src = 'asoul'
    else:
        fp = ROOT / 'raw' / 'tsd_extra' / 'daily' / d[:4] / f'{d[:7]}.parquet'
        q = pd.read_parquet(fp)
        cc = [c for c in q.columns if c.lower() in ('code', 'stock_id', 'symbol', 'id')][0]
        dc = [c for c in q.columns if c.lower() in ('date', 'trade_date')][0]
        oc = [c for c in q.columns if c.lower() in ('open', 'open_price')][0]
        m = q[(q[dc].astype(str).str[:10] == d) & (q[cc].astype(str) == x['code'])]
        raw = float(m[oc].iloc[0]) if len(m) else None; src = fp.name
    rows.append(dict(**x, raw_open=raw, src=src, ok=(raw is not None and abs(raw - x['panel_open']) < 1e-6)))
out['B2_sample'] = rows
del out['_c06_sample']
(MON / 'm12_engine_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
print(json.dumps(out, ensure_ascii=False, indent=1, default=float))
