#!/usr/bin/env python3
"""NEW-05 正式執行後的描述性檢查（不改判定、不重跑策略）：持有期間「參考價 ≠ 前一成交收盤」的日子，若改用收盤÷前收計算，
選中格每筆交易報酬差多少（量化 run_log 列出的參考價跳動）。用法：python3 -I -B post_refjump.py  → 印出，由呼叫端 tee -a run_log.txt。"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import talib as TL  # noqa: E402

IDX = TL.load_calendar(); C, F = TL.load_cases(); P = TL.load_px_long(set(C.stock_id))
COLS = sorted(set(C.stock_id) & set(P.code)); D = TL.build_panel(P, IDX, COLS)
t = pd.read_csv(HERE / 'trades_main.csv.gz')
CF = D['CF']; prev = np.vstack([np.full((1, CF.shape[1]), np.nan), CF[:-1]])
rows = []
for r in t.itertuples():
    j = int(r.j); a, b = int(r.ent_t) + 1, int(r.exit_t)
    g1 = np.prod(1 + D['R'][a:b, j])
    alt = np.where(D['has'][a:b, j], D['C'][a:b, j] / prev[a:b, j] - 1, 0.0)
    alt = np.where(np.isfinite(alt), alt, 0.0)
    g2 = np.prod(1 + alt)
    src = P[(P.code == r.code) & (P.date >= IDX[a]) & (P.date < IDX[b] if b < len(IDX) else True)].src.value_counts().to_dict()
    rows.append((r.case_id, r.code, r.ent_date, r.ret, g2 / g1 - 1, src))
X = pd.DataFrame(rows, columns=['case_id', 'code', 'ent_date', 'ret', 'diff_if_prevclose', 'src'])
X = X[X.diff_if_prevclose.abs() > 1e-9]
print('== post_refjump（描述，不改判定）', len(X), '筆交易受影響')
print(X.to_string())
print('受影響交易若改用收盤÷前收，報酬差合計（簡單加總）', float(X.diff_if_prevclose.sum()))
