#!/usr/bin/env python3
"""MON-47 第 4 步：(a) 每筆買進的成交值上限逐筆檢查（自寫引擎加買進紀錄）；(b) FINDINGS 關鍵數字逐項核對（自寫重算值 vs FINDINGS 文字）；
(c) H_MIX 成本×2（監控員描述，不是研究員的格、不改任何判定，只用來確認 H_MIX 事後觀察不能被讀成「通過」）。python3 -I -B mon47_check.py"""
import sys, json, pickle
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mon47_lib as M  # noqa: E402

OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon47')
D = M.load(); F = M.frozen_scores(D); IDX = D['IDX']
K = pickle.load(open(SCR / 'navs.pkl', 'rb')); navs = K['navs']; sig = K['sig']
e50 = navs['E50']; sb = M.st(e50, *M.OOS)
R = json.load(open(M.AG / 'mix03/results.json'))

print('== (a) 成交值上限逐筆')
for n in ('H_CASH', 'C_SEL', 'H_MIX'):
    r = M.combo(D, F, M.CELLS[n], sig)
    assert float((r['nav'] - navs[n]).abs().max()) == 0.0
    b = r['blog']; ratio = b['val'] / b['lim']
    t = IDX[b['t'].to_numpy()]
    print(f'  {n}: 買進 {len(b)} 筆；成交後市值÷上限 最大 {ratio.max():.4f}（>1 的筆數 {int((ratio > 1 + 1e-9).sum())}）；上限缺值 {int(b["lim"].isna().sum())}；'
          f'受上限綁住（≥0.99）{int((ratio >= 0.99).sum())} 筆（樣本外 {int(((ratio >= 0.99) & (t >= pd.Timestamp("2019-04-01"))).sum())}）')

print('== (b) 數字核對')
def S(n, w='oos'):
    return M.st(navs[n], *M.WINS[w])
chk = []
def c(label, mine, text, tol):
    chk.append(dict(item=label, mine=mine, findings=text, ok=abs(mine - text) <= tol))
for n, txt in {'H_CASH': 13.6, 'H_MIX': 11.8, 'C_SEL': 19.7, 'C_GAP': 13.2, 'C_5050': 19.4, 'E50': 21.8}.items():
    c(f'樣本外年化波動 {n}', S(n)['vol'] * 100, txt, 0.05)
x2s = R['x2']
c('C_SEL ×2 樣本外 MDD', x2s['C_SEL']['oos']['mdd'] * 100, -31.5, 0.05)
c('C_5050 ×2 樣本外 MDD', x2s['C_5050']['oos']['mdd'] * 100, -31.4, 0.05)
c('C_5050 ×2 樣本外年化', x2s['C_5050']['oos']['cagr'] * 100, 27.61, 0.005)
c('C_GAP ×2 樣本外年化', x2s['C_GAP']['oos']['cagr'] * 100, 25.26, 0.005)
c('H_CASH 樣本外 MDD 淺於 0050（點）', (S('H_CASH')['mdd'] - sb['mdd']) * 100, 11.7, 0.05)
c('H_CASH 年化少 0050（點）', (sb['cagr'] - S('H_CASH')['cagr']) * 100, 10.4, 0.05)
c('C_5050 MDD 淺於 0050（點）', (S('C_5050')['mdd'] - sb['mdd']) * 100, 4.6, 0.05)
c('D_GAP_ENG 與 C_GAP 樣本外年化差（點）', (S('C_GAP')['cagr'] - S('D_GAP_ENG')['cagr']) * 100, 0.2, 0.05)
for w, (a, b) in {'train': (17.39, -23.4), 'tune': (14.23, -6.2), 'full': (17.41, -23.4)}.items():
    c(f'H_CASH {w} 年化', S('H_CASH', w)['cagr'] * 100, a, 0.005); c(f'H_CASH {w} MDD', S('H_CASH', w)['mdd'] * 100, b, 0.05)
reg = R['regime']
c('C_SEL 全期空頭年化', reg['C_SEL']['full']['bear']['strat']['cagr'] * 100, -9.1, 0.05)
c('H_CASH 全期空頭年化', reg['H_CASH']['full']['bear']['strat']['cagr'] * 100, 8.3, 0.05)
GS = pd.read_csv(OUT / 'gap_state_split.csv'); g = GS[GS.defn == 'state(t-1)']
def gv(w, s, v):
    return float(g[(g.win == w) & (g.series == s) & (g.gap_state == v)]['ann'].iloc[0]) * 100
for (w, v, s), txt in {('train', 1, 'C_SEL'): 42.8, ('train', 1, 'E50'): 23.5, ('train', 0, 'C_SEL'): -3.9, ('train', 0, 'E50'): -9.4,
                       ('oos', 1, 'C_SEL'): 41.7, ('oos', 1, 'E50'): 62.6, ('oos', 0, 'C_SEL'): 10.6, ('oos', 0, 'E50'): 4.7,
                       ('full', 1, 'C_SEL'): 42.7, ('full', 1, 'E50'): 37.4, ('full', 0, 'C_SEL'): 1.3, ('full', 0, 'E50'): -2.3}.items():
    c(f'GAPUP 分日 {w} 狀態{v} {s}', gv(w, s, v), txt, 0.05)
for w, (on, off) in {'train': (1055, 1175), 'oos': (865, 976)}.items():
    c(f'GAPUP 分日 {w} 在場日數', float(g[(g.win == w) & (g.series == 'C_SEL') & (g.gap_state == 1)]['days'].iloc[0]), on, 0)
    c(f'GAPUP 分日 {w} 離場日數', float(g[(g.win == w) & (g.series == 'C_SEL') & (g.gap_state == 0)]['days'].iloc[0]), off, 0)
CK = pd.DataFrame(chk); CK.to_csv(OUT / 'findings_check.csv', index=False)
print(CK.round(4).to_string()); print('不符：', CK[~CK.ok]['item'].tolist())

print('== (c) H_MIX 成本×2（監控員描述）')
r2 = M.combo(D, F, M.CELLS['H_MIX'], sig, ck=2.0); s2 = M.st(r2['nav'], *M.OOS); k2 = M.kchk(s2, sb)
print(f"  H_MIX ×2 樣本外 {s2['cagr']:.4f}／{s2['mdd']:.4f}／{s2['sharpe']:.3f}；K1～K3 {k2}；（嚴 {S('H_MIX')['cagr']:.4f}／{S('H_MIX')['mdd']:.4f}／{S('H_MIX')['sharpe']:.3f}；"
      f"門檻 年化 ≥{sb['cagr']-0.05:.4f}、MDD ≥{sb['mdd']+0.10:.4f}、Sharpe >{sb['sharpe']:.3f}）")
s1 = M.st(navs['H_MIX'], *M.OOS, nt=4739)
print(f"  H_MIX 嚴 樣本外 DSR（N 4739）{s1['dsr']:.4f}；K3 餘裕 {(s1['cagr']-(sb['cagr']-0.05))*100:.2f} 點")
