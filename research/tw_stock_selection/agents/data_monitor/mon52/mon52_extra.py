#!/usr/bin/env python3
"""MON-52 描述性項目重算（自寫，不 import 研究員程式）：擾動（同種子逐次重現＋獨立種子）、walk-forward、安慰劑、全期中和、
SURGE 相關與 50/50、成本／波動、段落內 0050 報酬、2024-07～09 回撤拆解。用法：python3 -I -B mon52_extra.py"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mon52_lib as L

OUT = Path(__file__).resolve().parent
R6R = L.RS / 'agents' / 'new06r'
lines = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s); lines.append(s)

D = L.load(); idx = D['idx']; t0 = D['t0']
res = json.load(open(R6R / 'results.json'))
e50 = pd.Series(1e7 * D['P'][t0:] / D['P'][t0], index=idx[t0:])
E = L.stats(e50, *L.WIN['valid'])
k123 = lambda s: s['Sharpe'] > E['Sharpe'] and s['MDD'] >= E['MDD'] + 0.10 and s['CAGR'] >= E['CAGR'] - 0.05
M15 = D['EF15']
C = {nm: L.run(D, L.target_map(D, k, o, M15), 1.0) for nm, (k, o) in {**L.CELLS, **L.DESC}.items()}
nav, w, trd = C['GAPUP']

# ---------------- 1. 擾動：研究員同種子（20261206+j，每次一組 normal(0,σ,全表列數) 加在 M1B 年增率），逐次重現
P('[1] 擾動（GAPUP；K1～K4＝嚴與×2 的 K1～K3 都成立）')
rows = []
for j, sg in enumerate([0.05, 0.10, 0.20, 0.30, 0.50]):
    for lab, seed in (('同種子', 20261206 + j), ('獨立種子', 52000 + j)):
        rng = np.random.default_rng(seed); r_ = []
        for _ in range(200):
            mm = M15.copy(); mm['m1b'] = mm['m1b'] + rng.normal(0, sg, len(mm))
            tg = L.target_map(D, 'gapup', 0.0, mm)
            s1 = L.stats(L.run(D, tg, 1.0)[0], *L.WIN['valid'], Ns=(4766,)); s2 = L.stats(L.run(D, tg, 2.0)[0], *L.WIN['valid'])
            r_.append((k123(s1) and k123(s2), s1['Sharpe'], s1['MDD'], s1['DSR4766']))
        a = np.array(r_, float)
        row = dict(sigma=sg, seed=lab, pass_K1to4=a[:, 0].mean(), sh_med=np.median(a[:, 1]), sh_p10=np.quantile(a[:, 1], .1), mdd_p10=np.quantile(a[:, 2], .1), dsr_max=a[:, 3].max())
        rows.append(row)
        ref = res['perturbation'][f'{sg:.2f}']
        P(f'  σ={sg:.2f} {lab}: 全過 {row["pass_K1to4"]*100:.1f}% Sh 中位 {row["sh_med"]:.3f} P10 {row["sh_p10"]:.3f} MDD P10 {row["mdd_p10"]*100:.2f}% DSR 最大 {row["dsr_max"]:.3f}'
          + (f'  | results {ref["pass_K1to4"]*100:.1f}% {ref["sh_median"]:.3f} {ref["sh_p10"]:.3f} {ref["mdd_p10"]*100:.2f}% {ref["dsr_max"]:.3f}' if lab == '同種子' else ''))
pd.DataFrame(rows).to_csv(OUT / 'perturb_mine.csv', index=False)

# ---------------- 2. walk-forward
P('\n[2] walk-forward')
picks = {}; rr = []
for Y in range(2012, 2027):
    a_, b_ = '2008-01', f'{Y-1}-12'
    esh = L.stats(e50, a_, b_)['Sharpe']; cand = []
    for nm in L.CELLS:
        s_ = L.stats(C[nm][0], a_, b_)
        if s_['Sharpe'] > esh and L.nswitch(C[nm][2], a_, b_) >= 4:
            cand.append((s_['Sharpe'], s_['CAGR'], nm))
    pk = max(cand)[2] if cand else 'E50'; picks[Y] = pk
    src = e50 if pk == 'E50' else C[pk][0]
    r = src.pct_change(); rr.append(r[r.index.year == Y])
rw = pd.concat(rr); base = e50.index[e50.index < rw.index[0]][-1]
nwf = pd.concat([pd.Series([1e7], index=[base]), 1e7 * (1 + rw).cumprod()])
s1 = L.stats(nwf, '2012-01', '2026-10'); s2 = L.stats(nwf, *L.WIN['valid']); se = L.stats(e50, '2012-01', '2026-10')
P('  選格', picks, '＝results', {int(k): v for k, v in res['walk_forward']['picks'].items()} == picks)
P(f'  2012-01～2026-10 {s1["CAGR"]*100:.2f}%/{s1["MDD"]*100:.2f}%/{s1["Sharpe"]:.3f}；0050 {se["CAGR"]*100:.2f}%/{se["MDD"]*100:.2f}%/{se["Sharpe"]:.3f}；驗證 {s2["CAGR"]*100:.2f}%/{s2["Sharpe"]:.3f}')
P('  walk-forward 首年 2012 的窗＝2008-01～2011-12（4 年）；2014 起窗都含訓練段大部分，與訓練段重疊')

# ---------------- 3. 安慰劑
tg = L.target_map(D, 'gapup', 0.0, M15); tl = sorted(tg); wl = [tg[t] for t in tl]; n = len(wl)
pv = []; pt = []
for sh in range(1, n):
    ov = {tl[i]: wl[(i - sh) % n] for i in range(n)}
    nv = L.run(D, ov, 1.0)[0]; pv.append(L.stats(nv, *L.WIN['valid'])['Sharpe']); pt.append(L.stats(nv, *L.WIN['train'])['Sharpe'])
pv = np.array(pv); pt = np.array(pt)
vs = L.stats(nav, *L.WIN['valid'])['Sharpe']; ts = L.stats(nav, *L.WIN['train'])['Sharpe']
P(f'\n[3] 安慰劑 {n-1} 次：驗證勝過 {(pv < vs).mean()*100:.1f}%（{int((pv < vs).sum())}）、訓練 {(pt < ts).mean()*100:.1f}%；results {res["placebo"]["valid_sh_pct_rank"]*100:.1f}%／{res["placebo"]["train_sh_pct_rank"]*100:.1f}%')

# ---------------- 4. 全期中和、段落內 0050
epsf = L.episodes_valid(w, None, None); cbf = L.contrib(nav, e50, epsf); of = np.argsort(cbf)[::-1]
for kk in (1, 3):
    nn = L.neutral(nav, e50, [epsf[i] for i in of[:kk] if cbf[i] > 0]); s_ = L.stats(nn, *L.WIN['full'])
    P(f'\n[4] 全期中和前 {kk} 段（{[str(epsf[i][0].date()) for i in of[:kk]]}）全期 Sharpe {s_["Sharpe"]:.3f}' if kk == 1 else f'    全期中和前 {kk} 段 全期 Sharpe {s_["Sharpe"]:.3f}')
P(f'    0050 全期 Sharpe {L.stats(e50, *L.WIN["full"])["Sharpe"]:.3f}；全期 DSR4766 {L.stats(nav, *L.WIN["full"], Ns=(4766,))["DSR4766"]:.4f}')
for a_, b_ in (('2022-11-03', '2023-07-04'), ('2025-03-05', '2025-07-02'), ('2021-06-03', '2022-10-04')):
    P(f'    {a_}～{b_} 0050 段內報酬 {(np.prod(1 + e50.pct_change().loc[a_:b_]) - 1)*100:+.1f}%')

# ---------------- 5. 2024-07～09 回撤拆解
nv_ = nav
for a_, b_ in (('2024-07-11', '2024-08-02'), ('2024-08-02', '2024-09-03'), ('2024-09-03', '2024-09-04')):
    P(f'\n[5] ' if a_ == '2024-07-11' else '    ', f'GAPUP {a_}→{b_} {(nv_.loc[b_]/nv_.loc[a_]-1)*100:+.2f}%；0050 {(e50.loc[b_]/e50.loc[a_]-1)*100:+.2f}%')
P(f'    0050 2024-08-05 單日 {(e50.loc["2024-08-05"]/e50.loc["2024-08-02"]-1)*100:+.2f}%；2024-08-02 單日 {(e50.loc["2024-08-02"]/e50.loc["2024-08-01"]-1)*100:+.2f}%')
P(f'    0050 2024-07-11→2024-08-05 {(e50.loc["2024-08-05"]/e50.loc["2024-07-11"]-1)*100:+.2f}%')

# ---------------- 6. 成本、波動、SURGE
tv = L.stats(nav, *L.WIN['train']); vv = L.stats(nav, *L.WIN['valid'])
r = nav.pct_change()
for wn in ('train', 'valid'):
    lo, hi = pd.Period(L.WIN[wn][0], 'M').start_time, pd.Period(L.WIN[wn][1], 'M').end_time
    P(f'\n[6] ' if wn == 'train' else '    ', f'{wn} 年化波動 {r.loc[lo:hi].std(ddof=1)*np.sqrt(245)*100:.1f}%')
mw = (nav.index >= '2008-01-01'); yrs = mw.sum() / 245
P(f'    全期成本占淨值每年 {trd.loc[trd["date"] >= "2008-01-01", "cost"].sum() / nav[mw].mean() / yrs * 100:.2f}%（results {res["cells"]["GAPUP"]["stats"]["full"]["cost_pct_nav_per_year"]*100:.2f}%）')
sg = pd.read_csv(L.RS / 'agents' / 'long_base_v3' / 'base_daily_v3.csv.gz', parse_dates=['date']).set_index('date')['navC'].reindex(nav.index)
rg = sg.pct_change(fill_method=None)
for wn in ('train', 'valid', 'full'):
    lo, hi = pd.Period(L.WIN[wn][0], 'M').start_time, pd.Period(L.WIN[wn][1], 'M').end_time
    P(f'    相關 SURGE {wn} {r.loc[lo:hi].corr(rg.loc[lo:hi]):.2f}')
mix = 1e7 * (1 + 0.5 * r.fillna(0) + 0.5 * rg.fillna(0)).cumprod()
sm = L.stats(mix, *L.WIN['valid'])
P(f'    SURGE 50/50 驗證 {sm["CAGR"]*100:.2f}%/{sm["MDD"]*100:.2f}%/{sm["Sharpe"]:.3f}')
(OUT / 'extra_stdout.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
