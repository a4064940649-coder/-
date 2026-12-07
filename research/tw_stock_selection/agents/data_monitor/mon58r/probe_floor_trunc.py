#!/usr/bin/env python3
"""MON-58R：(1) 三個底線（v1.4 variants、v1.3、v1.2）是否真的被執行且接到最終判定（接線測試：替換凍結模組回傳值）；
(2) 策略序列起點由呼叫端決定（截短歷史以挑選 realized_preoos 窗、避開 ex_post）。只用 0050 合成策略。
用法：python3 -I -B probe_floor_trunc.py <鏡像根目錄> <輸出 json>"""
import sys, json, warnings
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / 'benchmark')); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import benchlib as B

D = B.Data(); cal = D.IDX
e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal); rf = pd.Series(D.rf, index=cal)
S0, TR0, TR1, OO0, OO1 = '2010-01-04', '2009-12-31', '2017-12-29', '2018-01-02', '2026-11-20'
P0 = {'BVOL': 0.0, 'B0050': 0.0, 'BVOL_REF': 0.0}
r = e50r.loc[S0:OO1]


def synth(k, alpha, sd=0.004, seed=7):
    g = np.random.default_rng(seed)
    return (k * r + (1 - k) * rf.loc[r.index] + alpha + g.normal(0, sd, len(r))).astype(float)


pk = lambda j: dict(verdict=j['verdict'], beat14=j['beat_v14_rules'], floors={k: j['floors'][k]['verdict'] for k in ('v1.3', 'v1.2')},
                    variants={k: (v['branch'], v['beat'], v['failed'], v['sigma_source'], round(v['sigma_star'], 4)) for k, v in j['variants'].items()})
OUT = {}
s = synth(0.75, 0.00035)
args = dict(train_start=TR0, train_end=TR1, oos_start=OO0, oos_end=OO1, with_sensitivity=False, p_adj=P0)
OUT['W0_reference_all_pass'] = pk(B.judge(s, **args))
orig = B._load_frozen
loaded = []


def patched(tag, ext=None, mode=None):
    m = orig(tag, ext)
    loaded.append(dict(tag=tag, file=str(Path(m.__spec__.origin).name)))
    if mode == 'v12_fail' and tag == 'v1.2':
        ev = m.evaluate
        def ev2(*a, **k):
            o = ev(*a, **k); o['verdict'] = '未打贏'; return o
        m.evaluate = ev2
    if mode == 'v13_fail' and tag == 'v1.3':
        jd = m.judge
        def jd2(*a, **k):
            o = jd(*a, **k); o['beat'] = False; o['verdict'] = '未打贏'; return o
        m.judge = jd2
    if mode == 'v13_raise' and tag == 'v1.3':
        def jd3(*a, **k):
            raise RuntimeError('模擬 v1.3 底線失敗')
        m.judge = jd3
    return m


for mode in ('v12_fail', 'v13_fail', 'v13_raise'):
    loaded.clear()
    B._load_frozen = lambda tag, ext=None, mode=mode: patched(tag, ext, mode)
    try:
        OUT[f'W1_{mode}'] = dict(result=pk(B.judge(s, **args)), loaded=list(loaded))
    except Exception as e:  # noqa
        OUT[f'W1_{mode}'] = dict(error=f'{type(e).__name__}: {e}', loaded=list(loaded))
    finally:
        B._load_frozen = orig
# v1.3 底線在 v1.4 內被包了 _safe_h（h 例外一律改 1.0）：確認 h 改值不影響 v1.3 判定（只影響報告欄）
def h_independence():
    res = {}
    for hv in (0.3, 1.0, 3.0):
        def pf(tag, ext=None, hv=hv):
            m = orig(tag, ext)
            if tag == 'v1.3':
                m.vol_ratio_h = lambda *a, **k: hv
            return m
        B._load_frozen = pf
        try:
            j = B.judge(s, **args); res[str(hv)] = j['floors']['v1.3']['verdict']
        finally:
            B._load_frozen = orig
    return res
OUT['W2_v13_floor_verdict_vs_forced_h'] = h_independence()
# (2) 截短策略歷史：k＝0.6（2010～2016）、1.0（2017 起，含評估窗）
k = np.where(r.index < pd.Timestamp('2017-01-01'), 0.6, 1.0)
g = np.random.default_rng(21)
sd_ = (k * r + (1 - k) * rf.loc[r.index] + 0.0003 + g.normal(0, 0.003, len(r))).astype(float)
OUT['T0_full_history_honest'] = pk(B.judge(sd_, TR0, TR1, OO0, OO1, with_sensitivity=False, p_adj=P0))
tr = sd_.loc['2017-01-03':]
for dec in (0.16, 0.18, 0.20):
    OUT[f'T1_truncated_start_2017_declared_{dec}'] = pk(B.judge(tr, '2016-12-30', TR1, OO0, OO1, declared_sigma=dec, with_sensitivity=False, p_adj=P0))
tr2 = sd_.loc['2017-08-01':]
OUT['T2_truncated_start_2017-08_lt126_preoos'] = pk(B.judge(tr2, '2017-07-31', TR1, OO0, OO1, declared_sigma=0.18, with_sensitivity=False, p_adj=P0))
json.dump(OUT, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
