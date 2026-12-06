#!/usr/bin/env python3
"""MON-36 A3／試驗數：LONG-S49 的 5 個非現行格（MA20、MA40、MA120、MA240、NONE；各 20 條＋×2 主路徑）是否與研究中心任何已存長期淨值逐日相同。
python3 -I -B trial_overlap.py → trial_overlap.json（log 追加 trial_overlap.log）
掃 agents/long_*/（不含 long_s49）與 s77_rule_from_early_period/ 的所有淨值 csv.gz（只讀）；每欄與起始值相同（差 < 1 元）的 S49 欄比最大絕對差；≤ 0.01 元算逐日相同。
另：S77 凍結格 Z24|MA120|N10|RANK2N|NOMKT|W10_70（nav_s77.csv.gz 'new'，100 萬、位移 0）對 LONG-S49 MA120 主路徑的逐日差、期末、年化。"""
import json, time, glob
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; S49 = HERE.parent; AG = S49.parent
fam = pd.read_csv(S49 / 'navs_family.csv.gz', index_col=0, parse_dates=True)
cols49 = [c for c in fam.columns if not c.startswith('MA60|')]
first = fam[cols49].iloc[0]
files = sorted(set(glob.glob(str(AG / 'long_*' / '*.csv.gz')) + glob.glob(str(AG / 's77_rule_from_early_period' / '*.csv.gz'))))
files = [f for f in files if '/long_s49/' not in f and 'trades' not in f and 'proxy' not in f]
matches = []; scanned = {}
for f in files:
    try:
        d = pd.read_csv(f, index_col=0, parse_dates=True)
    except Exception as e:
        scanned[f] = f'read error {e}'; continue
    d = d.select_dtypes('number')
    common = d.index.intersection(fam.index)
    scanned[f] = dict(cols=int(d.shape[1]), overlap_days=int(len(common)))
    if len(common) < 2000:
        continue
    A = fam.loc[common, cols49]; B = d.loc[common]
    for c in B.columns:
        b = B[c].to_numpy(float)
        if not np.isfinite(b).all():
            continue
        for c49 in cols49:
            if abs(b[0] - A[c49].iloc[0]) > 1.0:
                continue
            m = float(np.max(np.abs(b - A[c49].to_numpy())))
            if m <= 0.01:
                matches.append(dict(file=f.replace(str(AG) + '/', ''), col=str(c), s49_col=c49, max_abs=m, days=int(len(common))))
    del d, A, B
s77 = pd.read_csv(AG / 's77_rule_from_early_period' / 'nav_s77.csv.gz', index_col=0, parse_dates=True)
ma120 = fam['MA120|100萬|+0']
cm = s77.index.intersection(ma120.index)
def cagr245(s): return float((s.iloc[-1] / s.iloc[0]) ** (245 / (len(s) - 1)) - 1)
o = dict(n_files=len(files), scanned=scanned, matches=matches,
         s77_new_vs_long_s49_MA120_main=dict(days=int(len(cm)), max_abs_diff=float((s77.loc[cm, 'new'] - ma120.loc[cm]).abs().max()),
                                             n_days_equal_cents=int((s77.loc[cm, 'new'].round(2) == ma120.loc[cm].round(2)).sum()),
                                             final_s77_new=float(s77['new'].iloc[-1]), final_s49_MA120=float(ma120.iloc[-1]),
                                             cagr245_full_s77_new=cagr245(s77['new']), cagr245_full_s49_MA120=cagr245(ma120),
                                             s77_current_vs_base_v3_max_abs=float((s77.loc[cm, 'current'] - fam.loc[cm, 'MA60|100萬|+0']).abs().max())),
         finished=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
(HERE / 'trial_overlap.json').write_text(json.dumps(o, ensure_ascii=False, indent=1))
with open(HERE / 'trial_overlap.log', 'a', encoding='utf-8') as fh:
    fh.write(json.dumps(dict(n_files=len(files), n_matches=len(matches), s77=o['s77_new_vs_long_s49_MA120_main'], t=o['finished']), ensure_ascii=False) + '\n')
print(len(files), 'files;', len(matches), 'matches'); print(json.dumps(matches[:20], ensure_ascii=False)); print(json.dumps(o['s77_new_vs_long_s49_MA120_main'], ensure_ascii=False))
