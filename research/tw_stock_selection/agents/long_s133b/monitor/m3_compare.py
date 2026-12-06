#!/usr/bin/env python3
"""MON-30 m3：用 m1_out.pkl（我自己的淨值）自己算所有判定量，並對 results.json、nav_paths_v3.csv.gz 逐項比較。
python3 -I -B m3_compare.py > m3_out.txt
"""
import json, math, pickle
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

AG = Path('/home/user/-/research/tw_stock_selection/agents')
D = AG / 'long_s133b'
O = pickle.load(open(D / 'monitor/m1_out.pkl', 'rb'))
R = json.load(open(D / 'results.json'))
NAV = O['NAV']
CELLS = ['base'] + R['cells']
CAPS = ['60萬', '80萬', '100萬', '150萬', '200萬']
PATHS = [f'{c}|+{s}' for s in range(4) for c in CAPS]
MAIN = '100萬|+0'; FOUR = [f'100萬|+{s}' for s in range(4)]
N_TRIALS = 4436
IDX = NAV[('base', MAIN)].index

# ---------------------------------------------------------------- (a) 逐日淨值對 nav_paths_v3（到分）
NP = pd.read_csv(D / 'nav_paths_v3.csv.gz', index_col=0, parse_dates=True)
mx = 0.0; ndiff = 0
for c in CELLS:
    for p in PATHS:
        a = np.round(NAV[(c, p)].values, 2); b = NP[f'{c}|{p}'].values
        ndiff += int((np.abs(a - b) > 0.005).sum()); mx = max(mx, float(np.max(np.abs(a / b - 1))))
print(f'(a) 340 條（17 帳戶 × 20 條）逐日淨值 vs nav_paths_v3.csv.gz：到分不同的日數 {ndiff}、最大相對差 {mx:.2e}；日數 {len(IDX)}')
NM = pd.read_csv(D / 'nav_main.csv.gz', index_col=0, parse_dates=True)
d2 = max(float(np.max(np.abs(np.round(NAV[(c, MAIN)].values, 2) - NM[f'{c}|v3_strict'].values))) for c in CELLS)
print(f'    主路徑 17 帳戶 vs nav_main.csv.gz v3_strict 欄：最大絕對差 {d2:.4f} 元；0050 欄 vs 我 T.bench_nav() 最大差 {float(np.max(np.abs(np.round(O["bench"].values, 2) - NM["0050"].values))):.4f}')


# ---------------------------------------------------------------- (b) 自己的區間統計
def bounds(a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = IDX[(IDX >= pa.to_timestamp()) & (IDX <= pb.to_timestamp(how='end'))]
    pre = IDX[IDX < w[0]]
    return (pre[-1] if len(pre) else w[0]), w[0], w[-1]


WIN = dict(TR=('2008-01', '2018-12'), VA=('2019-01', '2026-10'), FULL=('2008-01', '2026-10'), A0815=('2008-01', '2015-06'), B1518=('2015-07', '2018-12'),
           VA1=('2019-01', '2023-12'), VA2=('2024-01', '2026-10'), D05=('2010-03', '2018-12'), OTR=('2015-07', '2021-12'), OVA=('2022-01', '2026-10'))
WB = {w: bounds(*v) for w, v in WIN.items()}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
         '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
nd = NormalDist()


def my_dsr(sr_ann, n, N, sk, ku, var_ann=0.25):
    sr = sr_ann / math.sqrt(245); v = var_ann / 245; g = 0.5772156649
    emax = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / N) + g * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - emax) * math.sqrt(n - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))


def st(nav, w):
    d0, w0, w1 = WB[w]
    s = nav.loc[d0:w1].values.astype(float)
    r = s[1:] / s[:-1] - 1; n = len(r)
    o = dict(CAGR=float(np.prod(1 + r) ** (245 / n) - 1), maxDD=float(np.min(s / np.maximum.accumulate(s) - 1)), sharpe=float(r.mean() / r.std(ddof=1) * math.sqrt(245)))
    rs = pd.Series(r)
    o['dsr'] = my_dsr(o['sharpe'], n, N_TRIALS, float(rs.skew()), float(rs.kurt() + 3))
    o['dsr04'] = my_dsr(o['sharpe'], n, N_TRIALS, float(rs.skew()), float(rs.kurt() + 3), 0.04)
    return o


S = {(c, p): {w: st(NAV[(c, p)], w) for w in WIN} for c in CELLS for p in PATHS}
BR = {(c, p): {k: float((NAV[(c, p)].loc[a:b] / NAV[(c, p)].loc[a:b].cummax() - 1).min()) for k, (a, b) in BEARS.items()} for c in CELLS for p in PATHS}


def ntr(c, w):
    t = O['TRD'][c]; d0, w0, w1 = WB[w]
    return int(((t.ent_date >= w0) & (t.exit_date <= w1) & (t.why != 'open_end')).sum())


# 對 results 逐項比
cmp = []
for c in CELLS:
    for p in PATHS:
        rr = R['paths'][c]['v3_strict'][p]
        for w in WIN:
            for f in ('CAGR', 'maxDD', 'sharpe'):
                cmp.append((c, p, w, f, S[(c, p)][w][f], rr['W'][w][f]))
        for k in BEARS:
            cmp.append((c, p, 'bear', k, BR[(c, p)][k], rr['bears'][k]))
    for w in ('TR', 'VA', 'OTR', 'OVA', 'D05'):
        cmp.append((c, MAIN, 'trades', w, ntr(c, w), R['paths'][c]['v3_strict'][MAIN]['trades'][w]))
    for w in ('VA', 'OVA', 'TR'):
        for f in ('dsr', 'dsr04'):
            cmp.append((c, MAIN, w, f, S[(c, MAIN)][w][f], R['paths'][c]['v3_strict'][MAIN]['W'][w][f]))
cd = pd.DataFrame(cmp, columns=['cell', 'path', 'win', 'field', 'mine', 'theirs'])
cd['diff'] = (cd.mine - cd.theirs).abs()
print(f'\n(b) 自算區間統計 vs results.json paths（v3 嚴，17×20×10 段×3 欄＋七段空頭＋筆數＋DSR）：{len(cd)} 項，最大差 {cd["diff"].max():.3e}（百分比欄以小數計）')
print(cd.sort_values('diff').tail(3).to_string())
cd.to_csv(D / 'monitor/m3_diff.csv.gz', index=False)


# ---------------------------------------------------------------- (c) 選格四條件、驗證三條件、C2
def select(w):
    b = S[('base', MAIN)][w]; bm4 = float(np.median([S[('base', p)][w]['sharpe'] for p in FOUR])); bt = ntr('base', w)
    rows = []
    for c in CELLS[1:]:
        x = S[(c, MAIN)][w]; m4 = float(np.median([S[(c, p)][w]['sharpe'] for p in FOUR])); t = ntr(c, w)
        ok = [x['sharpe'] >= b['sharpe'] + 0.05, x['maxDD'] >= b['maxDD'] - 0.01, m4 > bm4, t >= 0.7 * bt]
        rows.append(dict(cell=c, sh=x['sharpe'], d=x['sharpe'] - b['sharpe'], mdd=x['maxDD'], m4=m4, t=t, ok=ok, q=all(ok)))
    return b, bm4, bt, rows


def paired(c, w, f='CAGR'):
    d = np.array([S[(c, p)][w][f] - S[('base', p)][w][f] for p in PATHS]) * 100
    return float(np.median(d)), int((d > 1e-9).sum()), float(d.min()), float(d.max()), \
        float((np.median([S[(c, p)][w][f] for p in PATHS]) - np.median([S[('base', p)][w][f] for p in PATHS])) * 100)


for w, lab in (('TR', '主口徑訓練 2008-01～2018-12'), ('OTR', '原切法訓練 2015-07～2021-12'), ('D05', 'DATA-05 2010-03～2018-12')):
    b, bm4, bt, rows = select(w)
    print(f'\n(c) {lab}：基底 Sharpe {b["sharpe"]:.4f}、MDD {b["maxDD"] * 100:.2f}%、四路徑中位數 {bm4:.4f}、已出場 {bt}；合格 {sum(r["q"] for r in rows)} 格')
    for r in rows:
        rj = [x for x in (R['judge']['v3_strict']['select'] if w == 'TR' else R['judge']['v3_strict']['orig_split']['select'] if w == 'OTR' else R['judge']['v3_strict']['data05_select']['select'])['rows'] if x['cell'] == r['cell']][0]
        same = (rj['qualified'] == r['q']) and [rj['ok1'], rj['ok2'], rj['ok3'], rj['ok4']] == r['ok'] and abs(rj['sharpe'] - r['sh']) < 1e-9
        if w == 'TR' or r['q'] or not same:
            print(f'   {r["cell"]:26s} Sharpe {r["sh"]:.4f}（{r["d"]:+.4f}）MDD {r["mdd"] * 100:.2f} 四路徑 {r["m4"]:.4f} 已出場 {r["t"]} 條件 {["✓" if z else "✗" for z in r["ok"]]} '
                  f'{"合格" if r["q"] else ""}｜results 相同 {same}')
    if w == 'TR':
        ds = sorted(r['d'] for r in rows)
        print(f'   Sharpe 差範圍 {ds[0]:+.4f}～{ds[-1]:+.4f}；高於基底 {sum(d > 0 for d in ds)} 格；正差範圍 {min(d for d in ds if d > 0):+.4f}～{ds[-1]:+.4f}；'
              f'最接近 +0.05 門檻的距離 {min(abs(r["d"] - 0.05) for r in rows):.4f}')
        print(f'   PLEDGE 平均差 {np.mean([r["d"] for r in rows if "PLEDGE" in r["cell"]]):+.4f}、PDSELL {np.mean([r["d"] for r in rows if "PDSELL" in r["cell"]]):+.4f}')

C2 = 'rerank|PLEDGE|1'
print('\n(d) C2 rerank|PLEDGE|1 重判（自算）')
for w in ('VA', 'OVA'):
    x = S[(C2, MAIN)][w]; b = S[('base', MAIN)][w]; pm = paired(C2, w)
    ok1 = x['CAGR'] > b['CAGR'] or x['sharpe'] > b['sharpe']; ok2 = x['maxDD'] >= b['maxDD']; ok3 = x['dsr'] > 0.95
    print(f'   {w}: C2 {x["CAGR"] * 100:.2f}%／{x["sharpe"]:.3f}／{x["maxDD"] * 100:.2f}% DSR {x["dsr"]:.3f}（0.04：{x["dsr04"]:.3f}）｜基底 {b["CAGR"] * 100:.2f}%／{b["sharpe"]:.3f}／{b["maxDD"] * 100:.2f}% DSR {b["dsr"]:.3f}（{b["dsr04"]:.3f}）'
          f'｜(1){ok1} (2){ok2} (3){ok3}｜20 條配對中位數 {pm[0]:+.2f}、{pm[1]}/20、範圍 {pm[2]:+.2f}～{pm[3]:+.2f}、兩邊中位數相減 {pm[4]:+.2f} → {"未通過" if not (ok1 and ok2 and ok3) else "通過"}')
for w in ('A0815', 'B1518', 'VA1', 'VA2', 'TR'):
    pm = paired(C2, w)
    print(f'   {w}: 主路徑 C2 {S[(C2, MAIN)][w]["CAGR"] * 100:.2f}% 基底 {S[("base", MAIN)][w]["CAGR"] * 100:.2f}%｜20 條配對 {pm[0]:+.2f}／{pm[1]}（兩邊 {pm[4]:+.2f}）')
for k in BEARS:
    d = np.array([BR[(C2, p)][k] - BR[('base', p)][k] for p in PATHS]) * 100
    med, npos = float(np.median(d)), int((d > 1e-9).sum())
    lab = '較淺' if (npos >= 15 and med >= 1) else ('較深' if (npos <= 5 and med <= -1) else '差不多')
    print(f'   空頭 {k}: C2 {BR[(C2, MAIN)][k] * 100:.2f} 基底 {BR[("base", MAIN)][k] * 100:.2f}｜20 條 {med:+.2f}／{npos} {lab}')

# 逐年、拿掉最有利一年、集中度
nv = NAV[(C2, MAIN)]; nb = NAV[('base', MAIN)]
yr = lambda s: (s.groupby(s.index.year).last() / pd.concat([pd.Series([s.iloc[0]]), s.groupby(s.index.year).last().iloc[:-1]]).values - 1)
yd = (yr(nv) - yr(nb)) * 100
print(f'   逐年（C2−基底）贏 {int((yd > 1e-9).sum())} 年、輸 {int((yd < -1e-9).sum())} 年；輸最多 {yd.nsmallest(3).round(1).to_dict()}；贏最多 {yd.nlargest(3).round(1).to_dict()}')
d0, w0, w1 = WB['VA']
rc = nv.pct_change(); rb = nb.pct_change(); dates = IDX[(IDX > d0) & (IDX <= w1)]
dif = (rc - rb).loc[dates]; yb = int(dif.groupby(dif.index.year).sum().idxmax())
rc2 = rc.loc[dates].copy(); m = rc2.index.year == yb; rc2[m] = rb.loc[dates][m]
n = len(dates)
f = lambda r: (1 + r).prod() ** (245 / n)
print(f'   拿掉驗證段 C2 最有利的一年 {yb}：VA 年化差 {(f(rc.loc[dates]) - f(rb.loc[dates])) * 100:+.2f} → {(f(rc2) - f(rb.loc[dates])) * 100:+.2f}')
tc = O['TRD'][C2].groupby('code')['pnl'].sum(); tb = O['TRD']['base'].groupby('code')['pnl'].sum()
ix = tc.index.union(tb.index); dd = tc.reindex(ix).fillna(0) - tb.reindex(ix).fillna(0)
print(f'   交易損益差 {dd.sum() / 1e4:,.0f} 萬、期末淨值差 {(nv.iloc[-1] - nb.iloc[-1]) / 1e4:,.0f} 萬；少賺最多 {(dd.nsmallest(3) / 1e4).round(0).to_dict()}')

# ---------------------------------------------------------------- (e) 16 格配對表、P3、Spearman、七段空頭標籤
print('\n(e) 16 格 20 條配對（中位數／為正條數），自算 vs results')
bad = 0
for c in CELLS[1:]:
    line = []
    for w in ('TR', 'VA', 'A0815', 'B1518', 'VA1', 'VA2'):
        pm = paired(c, w); rj = R['judge']['v3_strict']['paired'][c][w]['CAGR']
        bad += (abs(pm[0] - rj['med']) > 1e-6) or (pm[1] != rj['npos'])
        line.append(f'{pm[0]:+.2f}/{pm[1]}')
    pm = paired(c, 'VA', 'maxDD'); rj = R['judge']['v3_strict']['paired'][c]['VA']['maxDD']; bad += (abs(pm[0] - rj['med']) > 1e-6) or (pm[1] != rj['npos'])
    line.append(f'MDD {pm[0]:+.2f}/{pm[1]}')
    labs = []
    for k in BEARS:
        d = np.array([BR[(c, p)][k] - BR[('base', p)][k] for p in PATHS]) * 100
        med, npos = float(np.median(d)), int((d > 1e-9).sum())
        lab = '較淺' if (npos >= 15 and med >= 1) else ('較深' if (npos <= 5 and med <= -1) else '差不多')
        bad += lab != R['judge']['v3_strict']['bears_paired'][c][k]['label']
        if lab != '差不多':
            labs.append(f'{k}{lab}')
    print(f'   {c:26s} ' + '  '.join(line) + '  ' + ' '.join(labs))
print(f'   不符項數 {bad}')
for w in ('TR', 'VA', 'OTR', 'OVA'):
    meds = {c: float(np.median([S[(c, p)][w]['CAGR'] for p in PATHS])) * 100 for c in CELLS}
    fam = float(np.median(list(meds.values()))); rank = 1 + sum(v > meds['base'] for k, v in meds.items() if k != 'base')
    rj = R['judge']['v3_strict']['P3'][w]
    print(f'   P3 {w}: 基底中位數 {meds["base"]:.2f} 家族 {fam:.2f} P3 {meds["base"] - fam:+.2f} 名次 {rank}／17｜results {rj["P3"]:+.2f} {rj["base_rank"]}')
a = pd.Series({c: np.median([S[(c, p)]['TR']['CAGR'] for p in PATHS]) for c in CELLS[1:]}); b = pd.Series({c: np.median([S[(c, p)]['VA']['CAGR'] for p in PATHS]) for c in CELLS[1:]})
print(f'   Spearman TR→VA {a.rank().corr(b.rank()):.3f}｜results {R["judge"]["v3_strict"]["spearman_TR_VA"]:.3f}')
ident = [c for c in CELLS[1:] if all(np.array_equal(NAV[(c, p)].values, NAV[('base', p)].values) for p in PATHS)]
print(f'   20 條逐位等於基底的格：{ident}（空＝16 格都計入試驗數）')

# ---------------------------------------------------------------- (f) 傾斜 size_min_frac_skip 明細（主路徑）
print('\n(f) 主路徑傾斜格 size_min_frac_skip 明細（我的重跑）')
for c in [x for x in CELLS if x.startswith('tilt')]:
    W = O['WARN'][c]
    print(f'   {c}: {len(W)} 次；size 掛勾查到 m 的 {O["DESC"][c]["hit"]} 次、查不到 {O["DESC"][c]["miss"]} 次')
    for w_ in W:
        t = int(w_['t'])
        print('     ', {k: (round(v, 4) if isinstance(v, float) else v) for k, v in w_.items()})
