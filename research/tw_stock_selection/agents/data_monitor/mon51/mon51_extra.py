#!/usr/bin/env python3
"""MON-51 補做（研究員未做、CHECKLIST D4 與 FINDINGS 四-6 相關；只描述，不改任何判定——本題歷史本來就不是判定依據）：
(1) D4 集中度：M3、M4、C_SEL 樣本外前 5／10 大贏家原持有期間禁買後重跑（引擎實跑）、規模中性前 10 占比；
(2) 容量：M3、M4、C_SEL 無成交值上限版本；(3) K2 對 2022 的依賴：去掉 2022 年後樣本外 MDD 差；(4) 2026-11 前推前現況不影響前推的檢查。
python3 -I -B -W ignore mon51_extra.py > extra_stdout.txt。不 import 研究員程式（讀 scratchpad/mon51/runs.pkl＝mon51_recompute 的自寫引擎結果）。"""
import sys, pickle
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon51_lib as M  # noqa: E402
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon51')
D = M.load(); F = M.frozen_scores(D); EO = M.e50_open(D)
IDX = D['IDX']; E = D['E50']; Tn = len(IDX); t0 = int(np.where(IDX == M.T0)[0][0])
g = M.regime(E)
per = IDX.to_period('M'); pos = pd.Series(np.arange(Tn), index=IDX)
ME = set(int(t) for t in pos.groupby(per).max().to_numpy() if per[t] < per[-1])
res = pickle.load(open(SCR / 'runs.pkl', 'rb'))
CELL = {'M3': M.CELLS['B3'], 'M4': M.CELLS['B4'], 'C_SEL': M.CELLS['C_SEL']}
e50 = pd.Series(E, IDX).iloc[t0:]; sb = M.st(e50, *M.OOS)
f3 = lambda s: f"{s['cagr']*100:.2f}%／{s['mdd']*100:.1f}%／{s['sharpe']:.3f}"
rows = []
print('== 1 D4 集中度（樣本外；引擎實跑禁買前 k 大贏家原持有期間、名單遞補）')
for n in ('M3', 'M4', 'C_SEL'):
    tr = res[n]['trades'].copy(); tr['pnl'] = tr['proceeds'] - tr['cost']
    ov = tr[IDX[tr['t_out'].to_numpy()] >= pd.Timestamp('2019-04-01')].sort_values('pnl', ascending=False)
    s0 = M.st(res[n]['nav'], *M.OOS)
    rows.append(dict(cell=n, ver='formal', cagr=s0['cagr'], mdd=s0['mdd'], sharpe=s0['sharpe']))
    for k in (5, 10):
        ban = {}
        for _, x in ov.head(k).iterrows():
            ban.setdefault(int(x['j']), []).append((int(x['t_in']), int(x['t_out'])))
        rb = M.mix04(D, F, CELL[n], g, EO, ban=ban, decide=ME); s = M.st(rb['nav'], *M.OOS); kk = M.kchk(s, sb)
        codes = [str(D['COLS'][int(j)]) for j in ov.head(k)['j']]
        print(f"  {n} 禁前 {k}：{f3(s)}（正式 {f3(s0)}）K1–K3 {kk['K1']}/{kk['K2']}/{kk['K3']}；名單 {codes}；未平倉 {int((~ov.head(k)['closed']).sum())}")
        rows.append(dict(cell=n, ver=f'ban_top{k}', cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], K123=all(kk.values()), codes=' '.join(codes)))
    tro = tr[IDX[tr['t_in'].to_numpy()] >= pd.Timestamp('2019-04-01')]
    rr = (tro['proceeds'] / tro['cost'] - 1).sort_values(ascending=False)
    sn = float(rr.head(10).clip(lower=0).sum() / rr.sum())
    print(f"  {n} 規模中性前 10 占樣本外進場段報酬和 {sn*100:.1f}%（{len(tro)} 段、未平倉 {int((~tro['closed']).sum())}）")
    rows.append(dict(cell=n, ver='size_neutral_top10_share', cagr=sn))
print('== 2 容量：無成交值上限（cap_pct＝∞）')
for n in ('M3', 'M4', 'C_SEL'):
    r = M.mix04(D, F, CELL[n], g, EO, cap_pct=np.inf, decide=ME); s = M.st(r['nav'], *M.OOS); kk = M.kchk(s, sb)
    ix = M.win(r['nav'], *M.OOS).index[1:]
    print(f"  {n} 無上限 樣本外 {f3(s)} K1–K3 {kk['K1']}/{kk['K2']}/{kk['K3']}；子帳戶現金 {float(r['fsc'].loc[ix].mean()):.3f}（正式 {float(res[n]['fsc'].loc[ix].mean()):.3f}）")
    rows.append(dict(cell=n, ver='nocap', cagr=s['cagr'], mdd=s['mdd'], sharpe=s['sharpe'], K123=all(kk.values())))
print('== 3 K2 對 2022 的依賴（樣本外 MDD；去掉 2022 年＝把 2022 日報酬設為 0 後串接）')
for n in ('M3', 'M4', 'C_SEL'):
    for tag, mask in (('含 2022', None), ('去 2022', 2022)):
        def mdd_of(nav):
            x = M.win(nav, *M.OOS); r = x.pct_change().fillna(0.0)
            if mask:
                r[r.index.year == mask] = 0.0
            c = (1 + r).cumprod(); return float((c / c.cummax() - 1).min())
        a, b = mdd_of(res[n]['nav']), mdd_of(e50)
        print(f'  {n} {tag}：MDD {a*100:.1f}%、0050 {b*100:.1f}%、差 {(a-b)*100:+.1f} 點（K2 門檻 +10）')
        rows.append(dict(cell=n, ver=f'K2_{tag}', mdd=a, e50_mdd=b))
print('== 4 樣本外 M3 回撤與 0050 回撤時點')
for n, nav in (('M3', res['M3']['nav']), ('0050', e50), ('C_SEL', res['C_SEL']['nav'])):
    x = M.win(nav, *M.OOS); dd = x / x.cummax() - 1; tb = dd.idxmin(); tp = x.loc[:tb].idxmax()
    print(f'  {n}：{tp.date()}→{tb.date()} {dd.min()*100:.1f}%')
pd.DataFrame(rows).to_csv(HERE / 'extra_mine.csv', index=False)
