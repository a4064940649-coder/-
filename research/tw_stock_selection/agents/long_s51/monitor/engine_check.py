"""MON-15 引擎層核對（不 import run_long_s51.py；只用 LONG-TOOL longtool.py，自寫禁買表、禁買掛勾、x2 摘要、日K比對）。
用法：python3 -I -B engine_check.py（一份面板 ~1.3GB）"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
MON = Path(__file__).resolve().parent; D = MON.parent; AG = D.parent; ROOT = AG.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402
P, U = T.panel(); T0 = int(P.t0)
nm = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
npth = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
R = json.loads((D / 'results.json').read_text())
out = {}
PAR = {'S70_D10': {}, 'S70_D8': dict(sat_w=0.7, div=8), 'S80_D10': dict(sat_w=0.8, div=10), 'S100_D12': dict(sat_w=1.0, div=12)}
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6); KEYS = [f'{int(c/1e4)}萬|+{s}' for s in range(4) for c in CAPS]

def ndiff(nav, ref):
    return int((np.abs(nav.round(2).to_numpy() - ref.to_numpy()) > 0.0051).sum())

def cagr(nav, a, b):
    lo = pd.Timestamp(a + '-01'); hi = pd.Timestamp(b + '-01') + pd.offsets.MonthEnd(0)
    w = nav[(nav.index >= lo) & (nav.index <= hi)]; pre = nav[nav.index < lo]
    s = pd.concat([pre.iloc[-1:], w]) if len(pre) else w
    return (s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1
def mdd(nav, a, b):
    lo = pd.Timestamp(a + '-01'); hi = pd.Timestamp(b + '-01') + pd.offsets.MonthEnd(0)
    w = nav[(nav.index >= lo) & (nav.index <= hi)]; pre = nav[nav.index < lo]
    s = pd.concat([pre.iloc[-1:], w]) if len(pre) else w
    return (s / s.cummax() - 1).min()

# 1. 主跑 4 格 × 3 口徑
main = {}
MAINR = {}
for c, kw in PAR.items():
    for vn, vkw in (('v3_strict', {}), ('v3_x2', dict(cost='x2')), ('v2_strict', dict(version='v2'))):
        r = T.run(**kw, **vkw)
        main[f'{c}|{vn}'] = ndiff(r.nav, nm[f'{c}|{vn}'])
        if vn == 'v3_strict':
            MAINR[c] = r
        del r
out['main_days_diff'] = main
# 2. 抽 3 條路徑
pth = {}
for c, cap, s in (('S70_D8', 6e5, 2), ('S70_D10', 8e5, 0), ('S100_D12', 2e6, 3), ('S80_D10', 1.5e6, 1)):
    r = T.run(**PAR[c], shift=s, capital=cap)
    pth[f'{c}|{int(cap/1e4)}萬|+{s}'] = ndiff(r.nav, npth[f'{c}|{int(cap/1e4)}萬|+{s}'])
    del r
out['paths_days_diff'] = pth

# 3. 買進抽樣與日K
tr = MAINR['S70_D8'].trades.reset_index(drop=True)
lot_viol = int(((pd.to_datetime(tr['ent_date']) < pd.Timestamp('2020-10-26')) & (tr['shares'] % 1000 != 0)).sum())
n_pre = int((pd.to_datetime(tr['ent_date']) < pd.Timestamp('2020-10-26')).sum())
n_odd_post = int(((pd.to_datetime(tr['ent_date']) >= pd.Timestamp('2020-10-26')) & (tr['shares'] % 1000 != 0)).sum())
out['C1_lot_rule'] = dict(n_trades=int(len(tr)), n_pre_20201026=n_pre, pre_non_lot=lot_viol, post_odd_lot_trades=n_odd_post)
idx = list(np.linspace(0, len(tr) - 1, 10).astype(int))
# 確保有 2020-10-26 前後各數筆
samp = tr.iloc[idx]
asoul = None; rows = []
for _, x in samp.iterrows():
    t = int(x['ent_t']); d = str(P.IDX[t].date()); code = str(x['code']); j = P.ci[code]
    po = float(P.O[t, j]); sh = int(x['shares']); cost = float(x['cost'])
    if d < '2015-07-01':
        if asoul is None:
            asoul = pd.read_csv(ROOT / 'raw' / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'open'], dtype={'code': str})
        m = asoul[(asoul['date'] == d) & (asoul['code'] == code)]
        raw = float(m['open'].iloc[0]) if len(m) else None; src = 'asoul_twse_2007_2015H1'
    else:
        fp = ROOT / 'raw' / 'tsd_extra' / 'daily' / d[:4] / f'{d[:7]}.parquet'
        if fp.exists():
            q = pd.read_parquet(fp)
            cc = [c for c in q.columns if c.lower() in ('code', 'stock_id', 'symbol', 'id')][0]
            dc = [c for c in q.columns if c.lower() in ('date', 'trade_date')][0]
            oc = [c for c in q.columns if c.lower() in ('open', 'open_price')][0]
            m = q[(q[dc].astype(str).str[:10] == d) & (q[cc].astype(str) == code)]
            raw = float(m[oc].iloc[0]) if len(m) else None; src = f'tsd_extra/daily/{d[:4]}/{fp.name}'
        else:
            raw = None; src = 'missing ' + str(fp)
    lot_ok = (sh % 1000 == 0) if d < '2020-10-26' else True
    rows.append(dict(date=d, code=code, shares=sh, panel_open=po, raw_open=raw, src=src, cost=cost,
                     cost_over_sh_open=cost / (sh * po), open_ok=(raw is not None and abs(raw - po) < 1e-6), lot_ok=bool(lot_ok)))
out['buy_sample'] = rows

# 4. V3：自寫最賺 5 筆（進場 ≥ 2019-01-01、why≠open_end、pnl 由大到小）
def top5(r):
    lg = r.trades_j
    x = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= pd.Timestamp('2019-01-01'))]
    return x.sort_values('pnl', ascending=False).head(5)
ban = {}
desc = {}
for c in ('S70_D10', 'S70_D8'):
    x = top5(MAINR[c])
    desc[c] = [[str(y.code), str(pd.Timestamp(y.ent_date).date()), str(pd.Timestamp(y.exit_date).date()), round(float(y.pnl))] for y in x.itertuples()]
    for y in x.itertuples():
        ban.setdefault(int(y.j), set()).add((int(y.ent_t), int(y.exit_t)))
out['V3_top5_mine'] = desc
mine_union = {str(P.COLS[j]): sorted([str(P.IDX[a].date()), str(P.IDX[b].date())] for a, b in v) for j, v in ban.items()}
theirs = {k: sorted(map(list, v)) for k, v in R['validation']['S70_D8']['V3_ban']['union'].items()}
out['V3_union_mine'] = mine_union
out['V3_union_equal'] = {k: sorted(v) for k, v in mine_union.items()} == {k: sorted(v) for k, v in theirs.items()}
# 第 6～10 名（看名次邊界）
for c in ('S70_D10', 'S70_D8'):
    lg = MAINR[c].trades_j
    x = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= pd.Timestamp('2019-01-01'))].sort_values('pnl', ascending=False).head(8)
    out[f'V3_top8_{c}'] = [[str(y.code), str(pd.Timestamp(y.ent_date).date()), round(float(y.pnl))] for y in x.itertuples()]
del MAINR; import gc; gc.collect()

def mkban():
    def f(c):
        return [j for j in c.order if not any(a <= c.t <= b for a, b in ban.get(int(j), ()))]
    return f
v3 = {'S70_D10': {}, 'S70_D8': {}}; viol = 0; ndays_viol = 0
for c in v3:
    for s in range(4):
        for cap in CAPS:
            r = T.run(**PAR[c], shift=s, capital=cap, entry=mkban())
            k = f'{int(cap/1e4)}萬|+{s}'
            v3[c][k] = cagr(r.nav, '2019-01', '2026-10')
            tj = r.trades
            for j, ivs in ban.items():
                code = str(P.COLS[j])
                for a, b in ivs:
                    ed = pd.to_datetime(tj['ent_date'])
                    viol += int(((tj['code'].astype(str) == code) & (ed >= P.IDX[a]) & (ed <= P.IDX[b])).sum())
            del r; gc.collect()
d3 = np.array([(v3['S70_D8'][k] - v3['S70_D10'][k]) * 100 for k in KEYS])
th = np.array([(R['v3_paths']['S70_D8'][k]['valid']['CAGR'] - R['v3_paths']['S70_D10'][k]['valid']['CAGR']) * 100 for k in KEYS])
out['V3_mine'] = dict(median=float(np.median(d3)), n_pos=int((d3 > 0).sum()), min=float(d3.min()), max_absdiff_vs_results=float(np.abs(d3 - th).max()),
                      violations_by_date=viol, cur_median=float(np.median([v3['S70_D10'][k] for k in KEYS])) * 100,
                      frz_median=float(np.median([v3['S70_D8'][k] for k in KEYS])) * 100)

# 5. 成本 ×2 的 20 條（自算）
x2 = {'S70_D10': {}, 'S70_D8': {}}
for c in x2:
    for s in range(4):
        for cap in CAPS:
            r = T.run(**PAR[c], shift=s, capital=cap, cost='x2')
            x2[c][f'{int(cap/1e4)}萬|+{s}'] = dict(train=cagr(r.nav, '2008-01', '2018-12'), valid=cagr(r.nav, '2019-01', '2026-10'),
                                                   full=cagr(r.nav, '2008-01', '2026-10'), vdd=mdd(r.nav, '2019-01', '2026-10'), tdd=mdd(r.nav, '2008-01', '2018-12'))
            del r; gc.collect()
X = {}
for sg in ('train', 'valid', 'full', 'vdd', 'tdd'):
    dd = np.array([(x2['S70_D8'][k][sg] - x2['S70_D10'][k][sg]) * 100 for k in KEYS])
    X[sg] = dict(median=float(np.median(dd)), n_pos=int((dd > 1e-12).sum()), n_ge025=int((dd >= 0.25).sum()))
X['train_median_diff_of_medians'] = float(np.median([x2['S70_D8'][k]['train'] for k in KEYS]) - np.median([x2['S70_D10'][k]['train'] for k in KEYS])) * 100
out['x2_paths_mine'] = X
out['x2_paths_results'] = {k: {kk: R['x2_paths_summary'][k][kk] for kk in ('median', 'n_pos', 'n_ge025')} for k in ('train', 'valid', 'full', 'valid_dd', 'train_dd')}
(MON / 'engine_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float))
print(json.dumps(out, ensure_ascii=False, indent=1, default=float))
