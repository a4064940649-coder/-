#!/usr/bin/env python3
"""MON-52 獨立重算 NEW-06R（日平均 EF15M01）：9 格嚴成本、GAPUP ×2／零成本、選格、K1～K6、DSR、切換、訊號差異、初值版、
與 nav_main.csv.gz／results.json／NEW-06 posthoc 比對；FINDINGS 描述性數字（逐年、空頭段、段落貢獻、2024-07、2026 年）。
用法：python3 -I -B mon52_recompute.py  （不 import 研究員程式；只讀研究員輸出檔做比對）"""
import sys, json, gzip
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mon52_lib as L

OUT = Path(__file__).resolve().parent
R6R = L.RS / 'agents' / 'new06r'; R6 = L.RS / 'agents' / 'new06'
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)

D = L.load()
idx = D['idx']; t0 = D['t0']
P(f'日曆 {idx[t0].date()}～{idx[-1].date()}，{len(idx) - t0} 列；執行日 {len(D["ex"])} 個（含 t0）')
e50 = pd.Series(1e7 * D['P'][t0:] / D['P'][t0], index=idx[t0:])

def all_cells(M):
    out = {}
    for nm, (kind, offw) in {**L.CELLS, **L.DESC}.items():
        tg = L.target_map(D, kind, offw, M)
        out[nm] = dict(tg=tg, **{c: L.run(D, tg, k) for c, k in (('s', 1.0), ('x2', 2.0), ('z', 0.0))})
    return out

C15 = all_cells(D['EF15']); C17 = all_cells(D['EF17']); CV = all_cells(D['VINT'])
NS = (4766, 4768, 4548, 9)
ev = {w: L.stats(e50, *L.WIN[w]) for w in L.WIN}

# ---------------- 1. 與研究員 nav_main 逐日比對
nm_ = pd.read_csv(R6R / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
nv_ = pd.read_csv(R6R / 'vintage' / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
rows = []
for nm in C15:
    for c, suf in (('s', ''), ('x2', '__x2'), ('z', '__zero')):
        mine = C15[nm][c][0]; theirs = nm_[nm + suf].reindex(mine.index)
        mv = CV[nm][c][0]; tv = nv_[nm + suf].reindex(mv.index)
        rows.append(dict(cell=nm + suf, max_abs_diff_vs_nav_main=float((mine - theirs).abs().max()),
                         max_abs_diff_vintage_vs_nav_vintage=float((mv - tv).abs().max()),
                         max_abs_mine_vintage_vs_mine_ef15=float((mv - mine).abs().max())))
    w_mine = C15[nm]['s'][1]; w_th = nm_[nm + '__w'].reindex(w_mine.index)
    rows[-1]['w_diff_days'] = int((w_mine - w_th).abs().gt(1e-12).sum())
rows.append(dict(cell='E50', max_abs_diff_vs_nav_main=float((e50 - nm_['E50'].reindex(e50.index)).abs().max())))
nc = pd.DataFrame(rows); nc.to_csv(OUT / 'nav_compare.csv', index=False)
P('\n[1] 逐日淨值對 nav_main.csv.gz（元）：最大差', f'{nc["max_abs_diff_vs_nav_main"].max():.3e}',
  '；初值版對 vintage/nav_main 最大差', f'{nc["max_abs_diff_vintage_vs_nav_vintage"].max():.3e}',
  '；我的初值版對我的 EF15 版最大差', f'{nc["max_abs_mine_vintage_vs_mine_ef15"].max():.3e}')

# ---------------- 2. 主表
res = json.load(open(R6R / 'results.json'))
tab = []
P('\n[2] 9 格嚴成本（年化%／MDD%／Sharpe；切換）＋對 results.json 差')
for nm in C15:
    nav, w, trd = C15[nm]['s']
    row = dict(cell=nm)
    for wn in ('train', 'valid', 'full'):
        st = L.stats(nav, *L.WIN[wn], Ns=NS if wn == 'valid' else ())
        row.update({f'{wn}_CAGR': st['CAGR'], f'{wn}_MDD': st['MDD'], f'{wn}_Sharpe': st['Sharpe']})
        if wn == 'valid':
            row.update({f'DSR{n}': st[f'DSR{n}'] for n in NS})
        rj = res['cells'][nm]['strict'][wn]
        row[f'{wn}_dmax'] = max(abs(st['CAGR'] - rj['CAGR']), abs(st['MDD'] - rj['maxDD']), abs(st['Sharpe'] - rj['sharpe']))
    row['sw_train'] = L.nswitch(trd, *L.WIN['train']); row['sw_valid'] = L.nswitch(trd, *L.WIN['valid']); row['sw_total'] = int(trd['prev'].notna().sum())
    tab.append(row)
    P(f'  {nm:9s} 訓 {row["train_CAGR"]*100:6.2f}/{row["train_MDD"]*100:7.2f}/{row["train_Sharpe"]:.3f} 驗 {row["valid_CAGR"]*100:6.2f}/{row["valid_MDD"]*100:7.2f}/{row["valid_Sharpe"]:.3f}'
      f' 全 {row["full_CAGR"]*100:6.2f}/{row["full_MDD"]*100:7.2f}/{row["full_Sharpe"]:.3f} 切換 {row["sw_train"]}+{row["sw_valid"]}={row["sw_total"]}'
      f' DSR4766 {row["DSR4766"]:.4f} | 對 results 最大差 {max(row["train_dmax"], row["valid_dmax"], row["full_dmax"]):.1e}')
for wn in ev:
    P(f'  0050 {wn}: {ev[wn]["CAGR"]*100:.2f}/{ev[wn]["MDD"]*100:.2f}/{ev[wn]["Sharpe"]:.4f}')
pd.DataFrame(tab).to_csv(OUT / 'recompute_table.csv', index=False)
T = {r['cell']: r for r in tab}

# ---------------- 3. 選格（NEW-06 PREREG 第九節原文）
elig = [nm for nm in L.CELLS if T[nm]['train_Sharpe'] > ev['train']['Sharpe'] and T[nm]['sw_train'] >= 4]
sel = max(elig, key=lambda n: (T[n]['train_Sharpe'], T[n]['train_CAGR']))
P('\n[3] 選格：0050 訓練 Sharpe', f'{ev["train"]["Sharpe"]:.4f}', '；合格', elig, '；選中', sel, '；results', res['selection']['eligible'], res['selection']['selected'])
P('    RATE12 訓練切換', T['RATE12']['sw_train'], '訓練 Sharpe', f'{T["RATE12"]["train_Sharpe"]:.3f}', '；若不設切換門檻，最高者仍是',
  max(L.CELLS, key=lambda n: T[n]['train_Sharpe']))
rk = sorted(L.CELLS, key=lambda n: -T[n]['train_Sharpe'])
P('    訓練 Sharpe 排序：', '、'.join(f'{n} {T[n]["train_Sharpe"]:.3f}' for n in rk))

# ---------------- 4. K1～K6
nav, w, trd = C15['GAPUP']['s']; navx = C15['GAPUP']['x2'][0]; navz = C15['GAPUP']['z'][0]
v = L.stats(nav, *L.WIN['valid'], Ns=NS); vx = L.stats(navx, *L.WIN['valid']); E = ev['valid']
k123 = lambda s: (s['Sharpe'] > E['Sharpe'], s['MDD'] >= E['MDD'] + 0.10, s['CAGR'] >= E['CAGR'] - 0.05)
K1, K2, K3 = k123(v); K4 = all(k123(vx)); K5 = v['DSR4766'] >= 0.95
eps = L.episodes_valid(w, *L.WIN['valid']); cb = L.contrib(nav, e50, eps)
imax = int(np.argmax(cb)); nn = L.neutral(nav, e50, [eps[imax]]); s6 = L.stats(nn, *L.WIN['valid']); K6 = s6['Sharpe'] > E['Sharpe']
P('\n[4] GAPUP 驗證：', f'{v["CAGR"]*100:.4f}% / MDD {v["MDD"]*100:.4f}%（{v["pk"]}→{v["tr"]}）/ Sh {v["Sharpe"]:.5f}；0050 {E["CAGR"]*100:.4f}% / {E["MDD"]*100:.4f}% / {E["Sharpe"]:.5f}')
P('    ×2：', f'{vx["CAGR"]*100:.4f}% / {vx["MDD"]*100:.4f}% / {vx["Sharpe"]:.5f}', '；K1～K3(×2)', k123(vx))
for wn in ('train', 'valid', 'full'):
    sx = L.stats(navx, *L.WIN[wn]); sz = L.stats(navz, *L.WIN[wn])
    P(f'    {wn}: ×2 {sx["CAGR"]*100:.2f}/{sx["MDD"]*100:.2f}/{sx["Sharpe"]:.3f}  零成本 {sz["CAGR"]*100:.2f}/{sz["Sharpe"]:.3f}')
P('    K1', K1, 'K2', K2, f'(門檻 {(E["MDD"]+0.1)*100:.2f}%, 餘裕 {(v["MDD"]-E["MDD"]-0.1)*100:.2f} 點)', 'K3', K3, f'(差 {(E["CAGR"]-v["CAGR"])*100:.2f} 點)', 'K4', K4)
P('    DSR：' + '、'.join(f'N{n} {v[f"DSR{n}"]:.5f}' for n in NS), '→ K5', K5, f'；skew {v["skew"]:.4f} kurt {v["kurt"]:.4f} n {v["n"]}')
P('    驗證段空手段落（策略−0050 對數）：')
for (s_, e_), c_ in zip(eps, cb):
    P(f'      {s_.date()}～{e_.date()} {c_:+.4f}')
P('    K6：最大段', eps[imax][0].date(), '～', eps[imax][1].date(), f'中和後 Sharpe {s6["Sharpe"]:.5f}（0050 {E["Sharpe"]:.5f}，餘裕 {s6["Sharpe"]-E["Sharpe"]:.4f}）→ K6', K6)
order = np.argsort(cb)[::-1]
for kk in (2, 3):
    n2 = L.neutral(nav, e50, [eps[i] for i in order[:kk]]); s2 = L.stats(n2, *L.WIN['valid'])
    P(f'    中和前 {kk} 段：Sharpe {s2["Sharpe"]:.3f} MDD {s2["MDD"]*100:.2f}%')
P('    MDD 中和前 1 段', f'{s6["MDD"]*100:.2f}%')
J = res['judgement']
P('    results.json：', {k: J[k] for k in ('K1', 'K2', 'K3', 'K4', 'K5', 'K6', 'verdict')}, 'DSR', J['valid']['dsr'], 'dsr_alt', res['dsr_alt'])

# ---------------- 5. 切換、訊號差異
def tgt_series(C, nm):
    return pd.Series({idx[t]: w_ for t, w_ in C[nm]['tg'].items()})
P('\n[5] 訊號：')
sigrows = []
for nm in L.MONEY_CELLS + ['RATE12', 'D1_MA200']:
    a = tgt_series(C15, nm); b = tgt_series(C17, nm); c = tgt_series(CV, nm)
    dif = a.index[(a != b).to_numpy()]; difv = a.index[(a != c).to_numpy()]
    ntr = int((dif < pd.Timestamp('2019-04-01')).sum())
    sw15 = int(C15[nm]['s'][2]['prev'].notna().sum()); sw17 = int(C17[nm]['s'][2]['prev'].notna().sum()); swv = int(CV[nm]['s'][2]['prev'].notna().sum())
    P(f'  {nm:9s} 切換 EF15 {sw15} EF17 {sw17} 初值 {swv} | EF15≠EF17 {len(dif)}（訓 {ntr}／驗 {len(dif)-ntr}，含 t0 列） | EF15≠初值 {len(difv)}')
    sigrows.append(dict(cell=nm, sw_EF15=sw15, sw_EF17=sw17, sw_vint=swv, diff_EF15_EF17=len(dif), diff_train=ntr, diff_valid=len(dif) - ntr, diff_EF15_vint=len(difv)))
pd.DataFrame(sigrows).to_csv(OUT / 'signal_diff.csv', index=False)
a = tgt_series(C15, 'GAPUP'); b = tgt_series(C17, 'GAPUP')
dset = sorted(str(d.date()) for d in a.index[(a != b).to_numpy()])
pc = json.load(open(R6R / 'precheck.json'))
cov = pd.read_csv(L.RS / 'raw' / 'ext_macro_vintage' / 'gapup_signal_init_vs_revised.csv', encoding='utf-8-sig')
P('  GAPUP 不同日期 = precheck.json', dset == sorted(pc['cells']['GAPUP']['EF15_vs_EF17']['dates']))
P('  COVERAGE 檔欄位', list(cov.columns))
fl = [c for c in cov.columns if 'flip_avg_rev_vs_asrun' in c]
if fl:
    dc = [c for c in cov.columns if 'date' in c][0]
    cd = sorted(str(pd.Timestamp(x).date()) for x in cov.loc[cov[fl[0]].astype(str).str.lower().isin(['true', '1']), dc])
    P('  GAPUP 不同日期 = COVERAGE flip_avg_rev_vs_asrun', dset == cd, len(cd))
# 與 NEW-06 switches 比對 EF17 版
s0 = pd.read_csv(R6 / 'switches_all.csv.gz', parse_dates=['date']); s1 = pd.read_csv(R6R / 'switches_all.csv.gz', parse_dates=['date'])
for nm in ['GAPUP', 'GAP0', 'RATE12', 'D1_MA200']:
    m17 = C17[nm]['s'][2]; m15 = C15[nm]['s'][2]
    o17 = s0[s0.cell == nm]; o15 = s1[s1.cell == nm]
    eq17 = list(zip(m17['date'], m17['target'])) == list(zip(o17['date'], o17['target']))
    eq15 = list(zip(m15['date'], m15['target'])) == list(zip(o15['date'], o15['target']))
    P(f'  {nm}：我的 EF17 交易＝new06 switches_all {eq17}（{len(m17)} 列）；我的 EF15 交易＝new06r switches_all {eq15}（{len(m15)} 列）')
g15 = set(zip(C15['GAPUP']['s'][2].query('prev==prev')['date'], C15['GAPUP']['s'][2].query('prev==prev')['target']))
g17 = set(zip(C17['GAPUP']['s'][2].query('prev==prev')['date'], C17['GAPUP']['s'][2].query('prev==prev')['target']))
P(f'  GAPUP 切換（日期＋方向）相同 {len(g15 & g17)}、原執行獨有 {len(g17 - g15)}、本次獨有 {len(g15 - g17)}')

# ---------------- 6. RATE12／D1 與 NEW-06 逐位相同；EF17 重建對 new06 nav
n0 = pd.read_csv(R6 / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
for nm in ['RATE12', 'D1_MA200', 'GAPUP', 'GAP0']:
    d_ = (C17[nm]['s'][0] - n0[nm].reindex(C17[nm]['s'][0].index)).abs().max()
    P(f'\n[6] {nm} 我的 EF17 版 對 new06 nav_main 最大差 {d_:.3e}' if nm == 'RATE12' else f'    {nm} 我的 EF17 版 對 new06 nav_main 最大差 {d_:.3e}')
for nm in ['RATE12', 'D1_MA200']:
    P(f'    {nm} new06r 對 new06 nav_main 最大差 {(nm_[nm] - n0[nm].reindex(nm_.index)).abs().max():.3e}')
r0 = json.load(open(R6 / 'results.json'))
v17 = L.stats(C17['GAPUP']['s'][0], *L.WIN['valid'], Ns=(4548,)); t17 = L.stats(C17['GAPUP']['s'][0], *L.WIN['train'])
nav17, w17, _ = C17['GAPUP']['s']; eps17 = L.episodes_valid(w17, *L.WIN['valid']); cb17 = L.contrib(nav17, e50, eps17)
s617 = L.stats(L.neutral(nav17, e50, [eps17[int(np.argmax(cb17))]]), *L.WIN['valid'])
P(f'    原執行（EF17）GAPUP 訓 {t17["CAGR"]*100:.2f}/{t17["Sharpe"]:.3f}/{t17["MDD"]*100:.2f} 驗 {v17["CAGR"]*100:.2f}/{v17["Sharpe"]:.3f}/{v17["MDD"]*100:.2f} DSR4548 {v17["DSR4548"]:.4f} K6 中和 {s617["Sharpe"]:.3f}')
P('    原執行 EITHER／GAP0 訓練 Sharpe', f'{L.stats(C17["EITHER"]["s"][0], *L.WIN["train"])["Sharpe"]:.3f}', f'{L.stats(C17["GAP0"]["s"][0], *L.WIN["train"])["Sharpe"]:.3f}')

# ---------------- 7. NEW-06 posthoc 日平均版逐位比較
ph = json.load(open(R6 / 'posthoc.json'))['sensitivity']['EOP']
P('\n[7] NEW-06 posthoc EOP（實為日平均）vs 本次：')
for wn in ('train', 'valid', 'full'):
    a_ = ph['res'][wn]; b_ = res['cells']['GAPUP']['strict'][wn]
    P(f'    {wn}: posthoc CAGR {a_["CAGR"]!r} Sh {a_["sharpe"]!r} MDD {a_["maxDD"]!r}')
    P(f'    {wn}: new06r  CAGR {b_["CAGR"]!r} Sh {b_["sharpe"]!r} MDD {b_["maxDD"]!r}  相同 {a_["CAGR"]==b_["CAGR"] and a_["sharpe"]==b_["sharpe"] and a_["maxDD"]==b_["maxDD"]}')
P('    posthoc x2_valid Sh', ph['x2_valid']['sharpe'], ' new06r x2 valid Sh', res['cells']['GAPUP']['x2']['valid']['sharpe'] if 'x2' in res['cells']['GAPUP'] else '')
P('    posthoc n_switch', ph.get('n_switch'), ' DSR4548', ph['res']['valid']['dsr'], ' new06r N4548', res['dsr_alt']['N4548'])

# ---------------- 8. 描述數字（逐年、空頭段、2024-07、2026）
ye = L.yearly(e50); y15 = L.yearly(C15['GAPUP']['s'][0]); y17 = L.yearly(C17['GAPUP']['s'][0])
P('\n[8] 逐年對 0050（百分點）本次／原執行：')
P('    ' + '  '.join(f'{y}:{(y15[y]-ye[y])*100:+.1f}/{(y17[y]-ye[y])*100:+.1f}' for y in sorted(ye)))
P(f'    2026（至 10-22）：本次 {y15[2026]*100:.2f}%、原執行 {y17[2026]*100:.2f}%、0050 {ye[2026]*100:.2f}%')
def seg(nav, a, b):
    s = nav.loc[:b]; pre = s.loc[:pd.Timestamp(a) - pd.Timedelta(days=1)]; s = pd.concat([pre.iloc[-1:], s.loc[a:]])
    return s.iloc[-1] / s.iloc[0] - 1, (s / s.cummax() - 1).min()
for nm_b, (a_, b_) in {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'), '2018': ('2018-01-01', '2018-12-31'),
                      '2020H1': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'), '2024-07~2025-04': ('2024-07-01', '2025-04-30')}.items():
    r1, m1 = seg(C15['GAPUP']['s'][0], a_, b_); r2, m2 = seg(e50, a_, b_)
    P(f'    空頭 {nm_b}: 本次 {r1*100:+.1f}/{m1*100:.1f}  0050 {r2*100:+.1f}/{m2*100:.1f}')
P('    GAPUP 2024 年前後目標（日期: 本次 EF15／原 EF17）：')
for t in D['ex']:
    d = idx[t]
    if pd.Timestamp('2023-05-01') <= d <= pd.Timestamp('2026-10-31'):
        a1 = C15['GAPUP']['tg'][t]; b1 = C17['GAPUP']['tg'][t]
        P(f'      {d.date()} {a1:.0f}/{b1:.0f}' + ('  *' if a1 != b1 else '') + f'  邊際 EF15 {L.margin_gapup(D["EF15"], pd.Period(d, "M")):+.3f} EF17 {L.margin_gapup(D["EF17"], pd.Period(d, "M")):+.3f}')
w15 = C15['GAPUP']['s'][1]; w17s = C17['GAPUP']['s'][1]
vmask = (w15.index >= '2019-04-01')
P(f'    驗證段空手天數比例：本次 {float((w15.shift(1)[vmask] < 1).mean())*100:.1f}%  原執行 {float((w17s.shift(1)[vmask] < 1).mean())*100:.1f}%')
mdd_j = nm_['GAPUP'].loc['2024-07-01':'2024-09-30']
P(f'    2024-07-11 淨值 {nm_["GAPUP"].loc["2024-07-11"]:.0f}，2024-09-04 {nm_["GAPUP"].loc["2024-09-04"]:.0f}，跌幅 {(nm_["GAPUP"].loc["2024-09-04"]/nm_["GAPUP"].loc["2024-07-11"]-1)*100:.2f}%；期間權重 {sorted(set(w15.loc["2024-07-11":"2024-09-04"]))}')
w_before = w15.loc['2024-07-11':'2024-09-04']
P('    其中權重=1 天數', int((w_before == 1).sum()), '／', len(w_before), '；權重改變日', [str(d.date()) for d in w_before.index[w_before.diff().fillna(0) != 0]])
# 原執行若 2024-07 仍在場？原執行 MDD
P(f'    原執行驗證 MDD {v17["MDD"]*100:.2f}%（{v17["pk"]}→{v17["tr"]}）；本次 {v["MDD"]*100:.2f}%（{v["pk"]}→{v["tr"]}）')
# 去掉 2024-07~09 這段的影響：本次 2024-07-02 若照原執行離場（反事實，描述）
tg_cf = dict(C15['GAPUP']['tg'])
for t in D['ex']:
    if idx[t] == pd.Timestamp('2024-07-02'):
        tg_cf[t] = C17['GAPUP']['tg'][t]
ncf = L.run(D, tg_cf, 1.0)[0]; scf = L.stats(ncf, *L.WIN['valid'])
P(f'    反事實（只把 2024-07-02 換成原執行目標 0，其餘 EF15）：驗證 MDD {scf["MDD"]*100:.2f}%（{scf["pk"]}→{scf["tr"]}）Sh {scf["Sharpe"]:.3f}')

# ---------------- 9. 其他：成本、權重、相關
trd15 = C15['GAPUP']['s'][2]
P('\n[9] GAPUP 切換每年', f'{trd15["prev"].notna().sum() / ((idx[-1]-idx[t0]).days/365.25):.2f}', '；平均權重 全期', f'{w15.loc["2008-01-01":].mean():.3f}', '驗證', f'{w15.loc["2019-04-01":].mean():.3f}')

(OUT / 'recompute_stdout.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
