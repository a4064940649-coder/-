#!/usr/bin/env python3
"""MON-48 檢查 4：e50_ohlc 資料檢查（B1／B2）、引擎前視擾動測試（B3）、FINDINGS 關鍵數字逐項核對（D1）。
python3 -I -B mon48_check.py > check_stdout.txt。不 import 研究員程式。"""
import sys, json, re, pickle, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon48_lib as M  # noqa: E402

MIX = M.AG / 'mix04'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon48')
print('== B1/B2 e50_ohlc')
print('  sha256', hashlib.sha256(M.OHLC_FILE.read_bytes()).hexdigest()[:16], '（DATA_MAP 登錄 81e8f981…）')
o = pd.read_csv(M.OHLC_FILE, parse_dates=['date']).set_index('date')
print(f'  {o.index.min().date()}～{o.index.max().date()} 共 {len(o)} 列；開盤不在[低,高]的列 {int(((o.open < o.low - 1e-9) | (o.open > o.high + 1e-9)).sum())}')
e = pd.read_csv(M.E50_FILE, parse_dates=['date']).set_index('date')['adj']
j = o.index.intersection(e.index)
r1 = o['close'].reindex(j).pct_change(); r2 = e.reindex(j).pct_change()
dd = (r1 - r2).abs().dropna()
print(f'  與 e50_spliced 同日收盤報酬比對 {len(dd)} 日：差 <0.01% 的日數 {int((dd < 1e-4).sum())}；差 ≥0.5% 的日數 {int((dd >= 5e-3).sum())}（除息、分割）')
print('  差 ≥0.5% 日期：', [str(d.date()) for d in dd[dd >= 5e-3].index][:20])
D = M.load(); IDX = D['IDX']
miss = [str(d.date()) for d in IDX[(IDX >= '2015-01-05')] if d not in o.index]
print('  2015-01-05 起市場日曆中 e50_ohlc 缺的日子：', miss, '；同日 E50_OK＝False 的日子：', [str(d.date()) for d in IDX[~D['EOK']] if d >= pd.Timestamp('2008-01-01')])
smp = ['2015-01-05', '2016-07-19', '2018-10-11', '2020-03-19', '2020-06-04', '2021-05-12', '2022-10-25', '2023-01-10', '2024-08-05', '2024-08-06', '2025-06-18', '2026-10-22']
EO = M.e50_open(D); E = D['E50']
for s in smp:
    t = np.where(IDX == pd.Timestamp(s))[0][0]
    print(f'   {s} 官方 開 {o.at[pd.Timestamp(s), "open"]:.2f} 收 {o.at[pd.Timestamp(s), "close"]:.2f}；含息收 {E[t]:.4f}；含息開 {EO[t]:.4f}；含息開÷前含息收−1 {EO[t]/E[t-1]-1:+.4%}')

print('== B3 前視擾動（自寫引擎；第 tcut 日之後的股價、0050 收盤／開盤全部擾動，tcut 收盤以前淨值應不變）')
F = M.frozen_scores(D); reg = M.regime(E); base = pickle.load(open(SCR / 'main.pkl', 'rb'))['res']
t0 = int(np.where(IDX == M.T0)[0][0])
rng = np.random.default_rng(48)
for cut in ('2011-06-30', '2020-03-10', '2024-08-02'):
    tc = int(np.where(IDX == pd.Timestamp(cut))[0][0])
    D2 = dict(D)
    for k in ('O', 'C'):
        A = D[k].copy(); A[tc + 1:] *= rng.uniform(0.8, 1.2, A[tc + 1:].shape); D2[k] = A
    E2 = E.copy(); E2[tc + 1:] *= np.exp(np.cumsum(rng.normal(0, 0.03, len(E) - tc - 1))); D2['E50'] = E2
    EO2 = EO.copy(); EO2[tc + 1:] = E2[tc:-1] * (1 + rng.normal(0, .01, len(E) - tc - 1))
    reg2 = M.regime(E2)
    for n in ('B3', 'B4', 'B6'):
        a = M.mix04(D2, F, M.CELLS[n], reg2, EO2)['nav']; b = base[n]['nav']
        k = tc - t0
        print(f'  {cut} {n}：截點以前最大差 {float((a.iloc[:k+1]-b.iloc[:k+1]).abs().max()):.2e} 元；截點後第 1 日差 {float(abs(a.iloc[k+1]-b.iloc[k+1])):.0f} 元')
    print(f'    環境截點以前相同 {bool(np.array_equal(reg2[:tc+1], reg[:tc+1]))}')

print('== D1 FINDINGS 關鍵數字核對')
R = json.load(open(MIX / 'results.json'))
tb = pd.read_csv(HERE / 'recompute_table.csv')
txt = (MIX / 'FINDINGS.txt').read_text()
rows = []
lines = [l for l in txt.splitlines() if l.startswith('| B') or l.startswith('| ★B4') or l.startswith('| 對照 C_SEL') or l.startswith('| 對照 0050')]
mapn = {'B1': 'B1', 'B2': 'B2', 'B3': 'B3', '★B4': 'B4', 'B5': 'B5', 'B6': 'B6', '對照 C_SEL': 'C_SEL', '對照 0050': 'E50'}
nbad = 0; nchk = 0
for l in lines:
    cells = [c.strip() for c in l.strip('|').split('|')]
    key = next((k for k in mapn if cells[0].startswith(k)), None)
    if key is None or len(cells) < 5 or '／' not in cells[1] or cells[1].count('／') != 2:
        continue
    n = mapn[key]
    for w, c in zip(('train', 'tune', 'oos', 'full'), cells[1:5]):
        a, m, s = [float(x.replace('−', '-')) for x in c.split('／')]
        x = tb[(tb.cell == n) & (tb.win == w)].iloc[0]
        ok = abs(a - round(x.cagr * 100, 2)) < 0.006 and abs(m - round(x.mdd * 100, 1)) < 0.06 and abs(s - round(x.sharpe, 3)) < 0.0006
        nchk += 1; nbad += (not ok)
        if not ok:
            print('  不符', n, w, c, (round(x.cagr * 100, 2), round(x.mdd * 100, 1), round(x.sharpe, 3)))
print(f'  第六節關鍵數字表 {nchk} 格（各含年化／MDD／Sharpe），不符 {nbad}')
m2 = json.load(open(M.AG / 'mix02/results.json'))['table']
for k, tag in (('X_TMVG_E3', '| 對照 MIX-02 X_TMVG_E3'), ('X_TMVG_E4', '| 對照 MIX-02 X_TMVG_E4')):
    l = next(l for l in txt.splitlines() if l.startswith(tag))
    cells = [c.strip() for c in l.strip('|').split('|')][1:5]
    bad = 0
    for w, c in zip(('train', 'tune', 'oos', 'full'), cells):
        a, m, s = [float(x.replace('−', '-')) for x in c.split('／')]
        v = m2[k][w]; bad += not (abs(a - round(v['cagr'] * 100, 2)) < 0.006 and abs(m - round(v['mdd'] * 100, 1)) < 0.06 and abs(s - round(v['sharpe'], 3)) < 0.0006)
    print(f'  {k} 四窗與 mix02/results.json 不符 {bad}')
print('  FINDINGS 第 6 節 sha256 前 16 碼：')
for f, p in (('results.json', '197a1ea1e1ba5e27'), ('nav_main.csv.gz', 'f5bf98b8951eaff2'), ('trades_main.csv.gz', '8c9b75af5c9cb53d'), ('switches_pick.csv', '9eb69af150762963'),
             ('k5_altdefs.csv', '1358b10d605c1029'), ('bull_episodes.csv', 'd9c13f60651bc418'), ('bull_swings.csv', '85408d6173aa7318')):
    h = hashlib.sha256((MIX / f).read_bytes()).hexdigest()[:16]
    print(f'    {f} {h} {"相符" if h == p else "不符 " + p}')
