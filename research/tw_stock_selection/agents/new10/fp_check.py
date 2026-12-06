"""NEW-10：確認 eval_post.build_all（正式模式的資料管線，只用 2015 起官方日K）在新制前資料上
重算的基準指紋，與 baseline.py 凍結值（placebo_frozen.json）一致。只讀 <= 2026-12-04。
執行：python3 -I -B fp_check.py 2>&1 | tee -a run_log.txt
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import u23lib as U  # noqa: E402
import eval_post as E  # noqa: E402

mx = U.BASE_END
cal = U.calendar(mx)
taiex = U.load_taiex(mx)
ev = U.load_events(mx)
px = U.load_tsd(mx, start='2014-11-01').assign(xflag=0)
ind = U.load_industry_pit()
frame = E.build_all(taiex[taiex['date'] >= pd.Timestamp('2014-06-01')], px, ev, ind, cal)
ok_all = True
for k, ref in E.FROZEN['baseline_fingerprint'].items():
    f = frame[k]
    x = f[(f['date'] >= U.MAIN_BASE_START) & (f['date'] <= U.BASE_END)]
    col = 'share_diff' if k == 'AI_minus_NE' else 'share'
    now = dict(n=int(len(x)), sum_y=float(x[col].sum()), sum_ln_rv20=float(x['ln_rv20'].sum()),
               sum_ln_rvc=float(x['ln_rvc'].sum()))
    ok = now['n'] == ref['n'] and all(abs(now[c] - ref[c]) < E.FP_TOL * max(1, abs(ref[c]))
                                      for c in ['sum_y', 'sum_ln_rv20', 'sum_ln_rvc'])
    ok_all &= ok
    print(k, 'OK' if ok else '不符', json.dumps(now), json.dumps({c: ref[c] for c in now}))
print('READ_LOG', U.READ_LOG)
print('指紋全部一致' if ok_all else '指紋不一致')
