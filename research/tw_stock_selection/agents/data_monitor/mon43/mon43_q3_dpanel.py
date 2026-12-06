# -*- coding: utf-8 -*-
"""MON-43 Q3：pplib.load_px_all（研究員向量化 data_panel 補列）對 new05/talib.py 的 load_px_long（原逐列迴圈）在真實資料上逐列比對。
這支是為了驗證研究員的函式，所以「只讀地」import 兩個被比對的函式（new05/talib.py 原檔、new09/pplib.py）；不改任何檔。
另與監控員自寫 mon43_panel.prices()（melt＋反向合併）三方比對。輸出 q3_dpanel.txt、q3_diff_rows.csv（若有差異）。"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = Path('/home/user/-/research/tw_stock_selection')
out = []
def P(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); out.append(s)

sys.path.insert(0, str(RS / 'agents/new09')); import pplib as PL  # noqa
t = time.time(); A = PL.load_px_all(); P(f'pplib.load_px_all {len(A)} 列 {time.time()-t:.0f}s 來源 {A.src.value_counts().to_dict()}')
sys.path.pop(0)
sys.path.insert(0, str(RS / 'agents/new05')); import talib as TL5  # noqa  new05 原檔（sha256 05c3925e…）
codes = set(A.code)
t = time.time(); B = TL5.load_px_long(codes); P(f'new05 talib.load_px_long（同代號集合 {len(codes)}）{len(B)} 列 {time.time()-t:.0f}s 來源 {B.src.value_counts().to_dict()}')
sys.path.insert(0, str(HERE)); import mon43_panel as MP  # noqa
C = MP.prices().rename(columns={'market': 'mkt'}); C['src'] = C.pri.map({0: 'tsd', 1: 'tpexh', 2: 'asoul', 3: 'dpanel'})
P(f'監控員自寫 prices() {len(C)} 列 來源 {C.src.value_counts().to_dict()}')

cols = ['open', 'close', 'ref', 'amount']
def comp(X, Y, nx, ny, only=None):
    if only:
        X = X[X.src == only]; Y = Y[Y.src == only]
    m = X.merge(Y, on=['code', 'date'], how='outer', suffixes=('_x', '_y'), indicator=True)
    lo = int((m._merge == 'left_only').sum()); ro = int((m._merge == 'right_only').sum()); b = m[m._merge == 'both']
    s = f'{nx} vs {ny}' + (f'（只看 {only}）' if only else '') + f'：兩邊都有 {len(b)}，只在 {nx} {lo}，只在 {ny} {ro}；'
    nd = 0; dif = []
    for c in cols + ['src', 'mkt']:
        x, y = b[c + '_x'], b[c + '_y']
        if c in cols:
            x = x.astype(float); y = y.astype(float)
            bad = ~((x == y) | (x.isna() & y.isna()) | (np.abs(x - y) <= 1e-9 * np.maximum(1, np.abs(y))))
        else:
            bad = x.astype(str) != y.astype(str)
        s += f'{c} 不同 {int(bad.sum())} '; nd += int(bad.sum())
        if bad.any():
            dif.append(b[bad].assign(col=c))
    P(s)
    return m, dif

m1, d1 = comp(A, B, 'pplib', 'talib原', 'dpanel')
m2, d2 = comp(A, B, 'pplib', 'talib原')
m3, d3 = comp(A, C, 'pplib', '監控員')
dd = d1 + d2 + d3
if dd:
    pd.concat(dd).head(2000).to_csv(HERE / 'q3_diff_rows.csv', index=False)
lo = m2[m2._merge != 'both']
if len(lo):
    P('pplib／talib 只在一邊的列（前 20）：'); P(lo[['code', 'date', 'src_x', 'src_y', '_merge']].head(20).to_string())
    P('只在一邊的代號分布：', lo.code.value_counts().head(20).to_dict())
(HERE / 'q3_dpanel.txt').write_text('\n'.join(out) + '\n', encoding='utf-8')
