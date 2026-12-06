#!/usr/bin/env python3
"""MON-10：BRD3 恰好等於門檻（2016-05）的「平手」月份。用分數（Fraction）精確算 BRD3，與 pandas rolling 浮點版比；
再把「平手不觸發」（＝原 S23 的處理）版本的凍結格跑 20 條路徑與主路徑，看判定是否改變。不 import 研究員程式。python3 -I -B c2_tie.py"""
import sys, json, time
from fractions import Fraction as Fr
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent.parent; AG = H.parent
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T
THR = 0.04310124711113451
R = json.loads((H / 'results.json').read_text())
PN = pd.read_csv(H / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
M = pd.read_csv(H / 'nav_main.csv.gz', parse_dates=['date']).set_index('date')
P, U = T.panel()
rec = {}
for s in (0, 1, 2, 3):
    rows = []
    def sel(c):
        fin = c.eligible; sc = np.nan_to_num(c.score, nan=-np.inf)
        rows.append((c.month, int(c.k), int((fin & (sc >= 2)).sum()), int(fin.sum()))); return None
    T.run(shift=s, selector=sel)
    F = pd.DataFrame(rows, columns=['month', 'k', 'nh', 'nf'])
    F['BRD'] = F['nh'] / F['nf'].clip(lower=1)
    F['BRD3_pd'] = F['BRD'].rolling(3, min_periods=1).mean()
    ex = []
    for i in range(len(F)):
        q = [Fr(int(F.nh[j]), max(int(F.nf[j]), 1)) for j in range(max(0, i - 2), i + 1)]
        ex.append(sum(q) / len(q))
    F['trig_pd'] = F['BRD3_pd'] < THR
    F['trig_ex'] = [e < Fr(THR) for e in ex]
    F['tie'] = [abs(float(e - Fr(THR))) < 1e-15 for e in ex]
    rec[s] = F
    print(f'位移 {s}: pandas 觸發 {int(F.trig_pd.sum())}（研究 {R["triggers_v3_B2_shift0"]["BRD_STOP_Q20"]["n_by_shift"][str(s)]}）；精確分數觸發 {int(F.trig_ex.sum())}；'
          f'平手月份 {F.loc[F.tie, "month"].tolist()}；pandas 與精確不同 {F.loc[F.trig_pd != F.trig_ex, "month"].tolist()}；'
          f'平手列 精確值−門檻 {[float(e - Fr(THR)) for e, t in zip(ex, F.tie) if t]}')
# 原 S23 在 2016-05 的處理
o = pd.read_csv(AG / 's23_market_regime' / 'regime_features.csv', float_precision='round_trip')
print('原 S23 regime_features 2016-05 BRD3 =', repr(o.loc[o.month == '2016-05', 'BRD3'].values[0]), ' 門檻', repr(THR), ' 原 S23 觸發？', bool(o.loc[o.month == '2016-05', 'BRD3'].values[0] < THR))
# 平手不觸發版本
def seg(nav, a, b):
    idx = nav.index; w = idx[(idx >= pd.Period(a, 'M').start_time) & (idx <= pd.Period(b, 'M').end_time)]
    pre = idx[idx < w[0]]; s = nav.loc[(pre[-1] if len(pre) else w[0]):w[-1]].to_numpy(float)
    return (s[-1] / s[0]) ** (245 / (len(s) - 1)) - 1, (s / np.maximum.accumulate(s) - 1).min()
def bear(nav, a, b):
    s = nav.loc[a:b].to_numpy(float); return (s / np.maximum.accumulate(s) - 1).min()
TRG = {s: set(rec[s].loc[rec[s].trig_pd & ~rec[s].tie, 'k']) for s in rec}
mk = lambda s, ban=None: (lambda c: [] if c.k in TRG[s] else (None if not ban else
                           ([j for j in c.default_targets if not any(a <= c.t_exec <= e for a, e in ban.get(int(j), ()))] or None)))
st = {}
for s in (0, 1, 2, 3):
    for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        key = f'{int(cap/1e4)}萬|+{s}'
        nf = T.run(shift=s, capital=cap, selector=mk(s)).nav; nb = PN['BASE|' + key]
        o_ = {}
        for nm, nav in (('FZ', nf), ('BASE', nb)):
            o_[nm] = {k: seg(nav, *ab) for k, ab in dict(train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), A=('2008-01', '2015-06')).items()}
            o_[nm]['b22'] = bear(nav, '2022-01-01', '2022-12-31'); o_[nm]['b24'] = bear(nav, '2024-07-01', '2025-04-30')
        st[key] = o_
        if key == '100萬|+0':
            main_nav = nf
K = list(st)
d = lambda f: np.array([f(st[k]['FZ']) - f(st[k]['BASE']) for k in K]) * 100
tc = d(lambda x: x['train'][0]); tdd = d(lambda x: x['train'][1]); tcal = d(lambda x: x['train'][0] / abs(x['train'][1])) / 100
impr = int((((tdd > 0) | (tcal > 0)) & (tc >= -1)).sum())
vd = d(lambda x: x['valid'][1]); vc = d(lambda x: x['valid'][0]); b22 = d(lambda x: x['b22']); b24 = d(lambda x: x['b24'])
print(f'平手不觸發版：T0 改善 {impr}/20、訓練年化差中位數 {np.median(tc):.2f}；V1 {int((vd>0).sum())}/20；V2 {np.median(vc):.2f}pp；V4 2022 {np.median(b22):.2f}（{int((b22>0).sum())}/20）、2024-07 {np.median(b24):.2f}（{int((b24>0).sum())}/20）')
ac = d(lambda x: x['A'][0]); ad = d(lambda x: x['A'][1])
print(f'  2008-01～2015-06 年化差中位數 {np.median(ac):.2f}（{int((ac>0).sum())}/20）、MDD 較淺 {int((ad>0).sum())}/20')
fz = M['BRD_STOP_Q20|v3|strict|B2']; ba = M['BASE|v3|strict|B2']
for k, ab in dict(seg_B=('2015-07', '2018-12'), train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), full=('2008-01', '2026-10')).items():
    print(f'  主路徑 {k}: 平手不觸發 {seg(main_nav, *ab)[0]*100:.2f}%/{seg(main_nav, *ab)[1]*100:.2f}%  研究版 {seg(fz, *ab)[0]*100:.2f}%/{seg(fz, *ab)[1]*100:.2f}%  原版 {seg(ba, *ab)[0]*100:.2f}%')
# V3（平手不觸發；禁買名單用主路徑原版與本版各前 5 筆）
rb = T.run(); rf = T.run(selector=mk(0))
ban = {}
for rr in (rb, rf):
    x = rr.trades_j; x = x[(x['why'] != 'open_end') & (pd.to_datetime(x['ent_date']) >= pd.Timestamp('2019-01-01'))].sort_values('pnl', ascending=False).head(5)
    for y in x.itertuples():
        ban.setdefault(int(y.j), []).append((int(y.ent_t), int(y.exit_t)))
v3 = []
for s in (0, 1, 2, 3):
    for cap in (6e5, 8e5, 1e6, 1.5e6, 2e6):
        TRG_s = TRG[s]
        a = T.run(shift=s, capital=cap, selector=lambda c: ([j for j in c.default_targets if not any(p <= c.t_exec <= q for p, q in ban.get(int(j), ()))] or None)
                  if len([j for j in c.default_targets if not any(p <= c.t_exec <= q for p, q in ban.get(int(j), ()))]) != len(c.default_targets) else None).nav
        b = T.run(shift=s, capital=cap, selector=lambda c, TRG_s=TRG_s: [] if c.k in TRG_s else (
            [j for j in c.default_targets if not any(p <= c.t_exec <= q for p, q in ban.get(int(j), ()))]
            if len([j for j in c.default_targets if not any(p <= c.t_exec <= q for p, q in ban.get(int(j), ()))]) != len(c.default_targets) else None)).nav
        v3.append((seg(b, '2019-01', '2026-10')[0] - seg(a, '2019-01', '2026-10')[0]) * 100)
print(f'  V3（平手不觸發）中位數 {np.median(v3):.2f}pp（{int((np.array(v3)>0).sum())}/20）')
