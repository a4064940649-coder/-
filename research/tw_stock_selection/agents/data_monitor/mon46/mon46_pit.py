#!/usr/bin/env python3
"""MON-46 B3 前視：把真實資料截到訊號日 s（價格、估值、0050、處置到 s；全額交割到 s＋1＝s 盤後公告；營收只留 s 所在月以前的月份；財報只留 avail ≤ s），
重算 s 的股池、全部因子百分位、環境、20 日均成交值，與全資料版逐格比較。python3 -I -B mon46_pit.py > pit_stdout.txt"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import mon46_lib as L  # noqa: E402
D = L.load_all(); F = L.factors(D); IDX = D['IDX']
for k in (60, 120, 158, 200, 225):
    s = int(F['S'][k]); p = pd.Period(IDX[s], 'M')
    Dt = {}
    for a, v in D.items():
        if isinstance(v, np.ndarray) and v.shape[:1] == (len(IDX),):
            Dt[a] = v[:s + 1].copy()
        else:
            Dt[a] = v
    Dt['FDX'] = D['FDX'][:s + 1]          # 已含 s＋1 名單（s 盤後公告）
    Dt['IDX'] = IDX[:s + 1]
    Dt['REV'] = D['REV'].loc[:p - 1]      # 訊號月 P 的營收（P＋1 月才公布）及以後全部拿掉
    Dt['FIN'] = D['FIN'][D['FIN']['avail'] <= s]
    Ft = L.factors(Dt); kt = len(Ft['S']) - 1
    assert Ft['S'][kt] == s
    same = {key: bool(np.array_equal(np.nan_to_num(F['Rk'][key][k], nan=-9), np.nan_to_num(Ft['Rk'][key][kt], nan=-9))) for key in F['Rk']}
    print(f'{IDX[s].date()}：股池相同 {np.array_equal(F["U"][k], Ft["U"][kt])}（{int(F["U"][k].sum())} 檔）、環境相同 {F["reg"][k] == Ft["reg"][kt]}、'
          f'adv20 相同 {np.array_equal(np.nan_to_num(F["adv20"][k]), np.nan_to_num(Ft["adv20"][kt]))}、因子全同 {all(same.values())} {"" if all(same.values()) else same}')
