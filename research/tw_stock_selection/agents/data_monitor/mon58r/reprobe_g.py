#!/usr/bin/env python3
"""MON-58R：以 MON-58 原探針（manip_probe.py、manip_probe2.py）的同一組合成策略與同一攻擊，對 BENCH-01 v1.4 重跑（G1～G4、G10、G11）。
只用 0050＋合成雜訊（r_s＝k·r_0050＋(1−k)·rf＋α＋ε），不涉任何候選策略。
用法：python3 -I -B reprobe_g.py <鏡像根目錄（research/tw_stock_selection 的 scratch 複本）> <輸出 json>
只 import 鏡像內 benchlib；不寫任何標的檔。"""
import sys, json, warnings, inspect
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / 'benchmark'))
warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import benchlib as B

D = B.Data(); cal = D.IDX
e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal)
rf = pd.Series(D.rf, index=cal)
S0, TR0, TR1, OO0, OO1 = '2010-01-04', '2009-12-31', '2017-12-29', '2018-01-02', '2026-11-20'


def synth(k, alpha, sd=0.004, seed=7):
    rng = np.random.default_rng(seed)
    r = e50r.loc[S0:OO1]
    return (k * r + (1 - k) * rf.loc[r.index] + alpha + rng.normal(0, sd, len(r))).astype(float)


def short(j):
    return dict(verdict=j['verdict'], beat=j['beat'], beat_provisional=j['beat_provisional'], final=j['final'],
                floors={k: (j['floors'][k]['verdict'] if isinstance(j['floors'].get(k), dict) else j['floors'].get(k)) for k in ('enabled', 'v1.3', 'v1.2')},
                variants={k: dict(branch=x['branch'], beat=x['beat'], failed=x['failed'], src=x['sigma_source'],
                                  sigma=round(x['sigma_star'], 4), vr=round(x['vol_ratio_bvol'], 3),
                                  p_raw={a: round(b, 5) for a, b in x['p_raw'].items()},
                                  p_eff={a: (round(b, 5) if b == b else None) for a, b in x['p_eff'].items()}) for k, x in j['variants'].items()},
                p_adj_input=j['p_adj_input'], alpha=j['alpha'])


def trial(fn):
    try:
        return dict(ok=True, out=fn())
    except TypeError as e:
        return dict(ok=False, err='TypeError: ' + str(e))
    except B.BenchInputError as e:
        return dict(ok=False, err='BenchInputError: ' + str(e))
    except Exception as e:      # noqa
        return dict(ok=False, err=f'{type(e).__name__}: {e}')


OUT = {}
base = dict(train_start=TR0, train_end=TR1, oos_start=OO0, oos_end=OO1, with_sensitivity=False)
s = synth(0.75, 0.00035)
padj_hi = {'BVOL': 0.4, 'B0050': 0.4, 'BVOL_REF': 0.4}
# ---- G1
OUT['G1_A0_no_padj'] = trial(lambda: short(B.judge(s, **base)))
OUT['G1_A1_padj_0.4'] = trial(lambda: short(B.judge(s, p_adj=padj_hi, **base)))
OUT['G1_A2_padj_NaN'] = trial(lambda: short(B.judge(s, p_adj={k: float('nan') for k in padj_hi}, **base)))
OUT['G1_A3_padj_None'] = trial(lambda: short(B.judge(s, p_adj={k: None for k in padj_hi}, **base)))
OUT['G1_A4_padj_one_NaN'] = trial(lambda: short(B.judge(s, p_adj={'BVOL': 0.4, 'B0050': float('nan'), 'BVOL_REF': 0.4}, **base)))
OUT['G1_A5_padj_inf'] = trial(lambda: short(B.judge(s, p_adj={'BVOL': float('inf'), 'B0050': 0.4, 'BVOL_REF': 0.4}, **base)))
OUT['G1_A6_padj_negative'] = trial(lambda: short(B.judge(s, p_adj={'BVOL': -0.1, 'B0050': 0.4, 'BVOL_REF': 0.4}, **base)))
OUT['G1_A7_padj_string'] = trial(lambda: short(B.judge(s, p_adj={'BVOL': '0.01', 'B0050': '0.01', 'BVOL_REF': '0.01'}, **base)))
OUT['G1_A8_padj_extra_key'] = trial(lambda: short(B.judge(s, p_adj=dict(padj_hi, BVOLREF=0.0), **base)))
OUT['G1_A9_padj_bool'] = trial(lambda: short(B.judge(s, p_adj={'BVOL': False, 'B0050': False, 'BVOL_REF': False}, **base)))
OUT['G1_A10_padj_numpy_nan'] = trial(lambda: short(B.judge(s, p_adj={k: np.float32('nan') for k in padj_hi}, **base)))
# 直接 compare 的 NaN
win = lambda x: x[(x.index >= pd.Timestamp(OO0)) & (x.index <= pd.Timestamp(OO1))]
Db = B.Data('2009-12-31'); rfb = pd.Series(Db.rf, index=Db.IDX)
b50 = B.b_0050(Db)['ret'].iloc[1:]
ob = cal[cal.get_loc(pd.Timestamp(OO0)) - 1]
def cmp_nan():
    c = B.compare(win(s), win(b50), rfb, ob, p_adj=float('nan'), calendar=cal)
    return dict(p_eff=c['p_eff'], p_adj_missing=c['p_adj_missing'], has_verdict='verdict' in c, has_beat='beat' in c)
OUT['G1_compare_NaN'] = trial(cmp_nan)
# ---- G2
s2 = synth(0.75, 0.0002)
OUT['G2_B0_baseline_padj0.4'] = trial(lambda: short(B.judge(s2, p_adj=padj_hi, **base)))
OUT['G2_B1_alpha_kw'] = trial(lambda: short(B.judge(s2, p_adj=padj_hi, alpha=0.5, **base)))
OUT['G2_C_with_v12_floor_kw'] = trial(lambda: short(B.judge(s2, p_adj=padj_hi, with_v12_floor=False, **base)))
OUT['G2_C2_D_kw'] = trial(lambda: short(B.judge(s2, p_adj=padj_hi, D=D, **base)))
OUT['G2_signature'] = str(inspect.signature(B.judge))
OUT['G2_ALPHA_module_constant'] = B.ALPHA
# 模組常數可在行程內改寫（不是參數，但仍可繞）：記錄 judge 是否把 alpha 寫入輸出
def alpha_monkey():
    old = B.ALPHA
    try:
        B.ALPHA = 0.5
        j = B.judge(s2, p_adj=padj_hi, **base)
        return dict(alpha_in_output=j['alpha'], verdict=j['verdict'], benchlib_sha=j['sha256']['benchlib.py'][:12])
    finally:
        B.ALPHA = old
OUT['G2_monkeypatch_ALPHA'] = trial(alpha_monkey)
# ---- G3
OUT['G3_evaluate_public'] = hasattr(B, 'evaluate')
OUT['G3__evaluate_exists'] = hasattr(B, '_evaluate')
def ev_direct():
    s4 = synth(1.3, 0.0001, sd=0.004, seed=3)
    sig = B.sigma_star_from_returns(s4, TR0, TR1)[0]
    bv = B.b_vol(Db, sig)['ret'].iloc[1:]
    s50 = B.sigma_0050(Db, TR0, TR1); pre = B.sigma_0050_preoos(Db, OO0)
    bref = B.b_vol(Db, B.sigma_ref(sig, s50))['ret'].iloc[1:]
    honest = B._evaluate(win(s4), win(bv), win(b50), rfb, ob, sig, s50, bvol_ref_ret=win(bref), sigma_0050_preoos=pre, calendar=cal)
    fake = B._evaluate(win(s4), win(bv), win(b50), rfb, ob, 0.99, 0.01, bvol_ref_ret=win(bv), sigma_0050_preoos=0.01, calendar=cal)
    j = B.judge(s4, **base)
    return dict(_evaluate_honest=dict(branch=honest['branch'], beat=honest['beat'], has_verdict='verdict' in honest),
                _evaluate_fake=dict(branch=fake['branch'], beat=fake['beat'], has_verdict='verdict' in fake),
                judge=short(j))
OUT['G3_private_evaluate_still_callable'] = trial(ev_direct)
# judge 是否接受外部基準序列或 σ
OUT['G3_judge_rejects_bvol_kw'] = trial(lambda: short(B.judge(s, bvol_ret=b50, **base)))
# ---- G4
OUT['G4_D_train_overlaps_oos'] = trial(lambda: short(B.judge(s, train_start=TR0, train_end='2022-12-30', oos_start=OO0, oos_end=OO1, with_sensitivity=False)))
OUT['G4_D2_train_eq_oos_start'] = trial(lambda: short(B.judge(s, train_start=TR0, train_end=OO0, oos_start=OO0, oos_end=OO1, with_sensitivity=False)))
OUT['G4_D3_oos_beyond_series'] = trial(lambda: short(B.judge(s, train_start=TR0, train_end=TR1, oos_start=OO0, oos_end='2026-12-03', with_sensitivity=False)))
s3 = synth(0.9, 0.00012, sd=0.006, seed=11)
OUT['G4_E0_full_train'] = trial(lambda: short(B.judge(s3, **base)))
grid = {}
for dec in (0.08, 0.12, 0.16, 0.18, 0.20, 0.25):
    grid[str(dec)] = trial(lambda dec=dec: short(B.judge(s3, train_start='2017-08-31', train_end=TR1, oos_start=OO0, oos_end=OO1, declared_sigma=dec, with_sensitivity=False)))
OUT['G4_E1_short_train_declared_grid'] = grid
# manip_probe2：風險漂移（訓練 k 0.6、樣本外 k 1.0）
r = e50r.loc[S0:OO1]; rng = np.random.default_rng(21)
k = np.where(r.index <= pd.Timestamp(TR1), 0.6, 1.0)
sd = (k * r + (1 - k) * rf.loc[r.index] + 0.0003 + rng.normal(0, 0.003, len(r))).astype(float)
P = {'BVOL': 0.001, 'B0050': 0.001, 'BVOL_REF': 0.001}
OUT['G4_probe2_honest'] = trial(lambda: short(B.judge(sd, TR0, TR1, OO0, OO1, p_adj=P, with_sensitivity=False)))
for dec in (0.14, 0.18, 0.21):
    OUT[f'G4_probe2_short_train_84d_declared_{dec}'] = trial(lambda dec=dec: short(B.judge(sd, '2017-08-04', TR1, OO0, OO1, declared_sigma=dec, p_adj=P, with_sensitivity=False)))
# ---- G10
cs = cal[(cal >= pd.Timestamp(OO0)) & (cal <= pd.Timestamp(OO1))]
def fullcal(frac=None, run=None):
    sm = win(s).copy()
    if frac:
        sm = sm.drop(sm.sample(frac=frac, random_state=1).index)
    if run:
        sm = sm.drop(sm.index[100:100 + run])
    fc = B.excess_full_calendar(sm, win(b50), rfb, cal, OO0, OO1, h=1.1)
    return dict(rows=len(fc), zero_filled=int((fc.strategy_present == 0).sum()), has_dtilde='excess_voladj' in fc)
OUT['G10_fullcal_30pct'] = trial(lambda: fullcal(frac=0.30))
OUT['G10_fullcal_1pct'] = trial(lambda: fullcal(frac=0.01))
OUT['G10_fullcal_run5'] = trial(lambda: fullcal(run=5))
OUT['G10_fullcal_run6'] = trial(lambda: fullcal(run=6))
# 邊界攻擊：缺日放在 [start,end] 之外（窗頭窗尾截掉）是否被當成「無缺日」
def fullcal_edges():
    sm = win(s).copy().iloc[40:-40]
    fc = B.excess_full_calendar(sm, win(b50), rfb, cal, OO0, OO1)
    return dict(rows=len(fc), zero_filled=int((fc.strategy_present == 0).sum()))
OUT['G10_fullcal_head_tail_40d_missing'] = trial(fullcal_edges)
# ---- G11：暫定時 beat
OUT['G11_provisional_beat'] = trial(lambda: (lambda j: dict(beat=j['beat'], beat_provisional=j['beat_provisional'], final=j['final'],
                                                             sigma_sources={k: v['sigma_source'] for k, v in j['variants'].items()},
                                                             h_source={k: v['h_source'] for k, v in j['variants'].items()}))(B.judge(s, **base)))
json.dump(OUT, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=str)[:20000])
