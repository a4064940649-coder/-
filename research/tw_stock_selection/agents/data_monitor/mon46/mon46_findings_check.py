#!/usr/bin/env python3
"""MON-46：FINDINGS 第五節對照表 15 列×（4 段×3 數＋×2 全期）逐一與監控員自算（recompute_table.csv、mon46_lib 成本×2）比對，容許捨入。
python3 -I -B mon46_findings_check.py > findings_check_stdout.txt"""
import sys, re
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mon46_lib as L  # noqa: E402

tab = pd.read_csv(HERE / 'recompute_table.csv').set_index(['cell', 'win'])
txt = (L.AG / 'mix02/FINDINGS.txt').read_text()
sec = txt[txt.index('五、對照表'):txt.index('各家族樣本外中位數')]
name = {'0050': 'E50', '凍結 P_TMVG_L200_M52_N10Q': 'P_TMVG_L200_M52_N10Q', '單因子 趨勢 T120': 'REF_T120', '單因子 52 週高 M52': 'REF_M52',
        '單因子 6-1 動能': 'REF_M61', '單因子 價值': 'REF_V', '單因子 營收成長': 'REF_GR', '單因子 20 日反轉': 'REF_X20',
        '等權合成 TMVG（20 檔月換）': 'C_TMVG', '等權合成 全 5 因子': 'C_TMVGX', '等權合成 MVG': 'C_MVG', '環境曝險 TMVG E4（空頭全出）': 'X_TMVG_E4',
        '環境曝險 MVG E4': 'X_MVG_E4', '環境曝險 TMVG E3': 'X_TMVG_E3', '環境切換權重 RS E1': 'RS_E1', '條件串接 L200→V+G→M52': 'K_L200_VG_M52'}
bad = 0; n = 0
for line in sec.splitlines():
    if not line.startswith('|') or '訓練 2008-16' in line:
        continue
    parts = [p.strip() for p in line.strip('|').split('|')]
    cell = name[parts[0]]
    for w, p in zip(('train', 'tune', 'oos', 'full'), parts[1:5]):
        a, m, s = [float(x.replace('−', '-')) for x in p.split('／')]
        r = tab.loc[(cell, w)]
        for lab, fv, mv, tol in (('年化', a, r.cagr * 100, 0.0051), ('MDD', m, r.mdd * 100, 0.051), ('Sharpe', s, r.sharpe, 0.0051)):
            n += 1
            if abs(fv - mv) > tol:
                bad += 1; print(f'不符 {cell} {w} {lab}: FINDINGS {fv} 自算 {mv:.4f}')
print(f'第五節對照表：比對 {n} 個數，不符 {bad}')
