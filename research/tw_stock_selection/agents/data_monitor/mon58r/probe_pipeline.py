#!/usr/bin/env python3
"""MON-58R：mtlib.p_adj_pipeline（MT_SPEC v1.2 5.6）與 judge(p_adj) 介面的對抗測試。只用 0050 合成策略與合成競爭者矩陣，不涉任何候選。
用法：python3 -I -B probe_pipeline.py <鏡像根目錄> <輸出 json>"""
import sys, json, copy, time, warnings
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / 'benchmark')); sys.path.insert(1, str(ROOT / 'governance')); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import benchlib as B
import mtlib as M

D = B.Data(); cal = D.IDX
e50r = pd.Series(np.r_[np.nan, D.C[1:] / D.C[:-1] - 1], index=cal); rf_all = pd.Series(D.rf, index=cal)
S0, TR0, TR1, OO0, OO1 = '2016-01-04', '2023-06-30', '2023-12-29', '2024-01-02', '2026-11-20'
r = e50r.loc[S0:OO1]; g = np.random.default_rng(42)
s = (0.85 * r + 0.15 * rf_all.loc[r.index] + 0.00025 + g.normal(0, 0.004, len(r))).astype(float)
J = B.judge(s, TR0, TR1, OO0, OO1, declared_sigma=0.15, with_sensitivity=False)
JJ = json.loads(B.judge_json(J))
base = cal[cal.get_loc(s.index[0]) - 1]
Db = B.Data(base); rfb = pd.Series(Db.rf, index=Db.IDX)
win = lambda x: x[(x.index >= pd.Timestamp(OO0)) & (x.index <= pd.Timestamp(OO1))]
b50 = B.b_0050(Db)['ret'].iloc[1:]
s_oos = win(s); T = len(s_oos); rfo = win(rfb)


def cand_for(jv, shift=0.0):
    sig = jv['sigma_star']; sref = jv['sigma_ref']
    bench = {'BVOL': win(B.b_vol(Db, sig)['ret'].iloc[1:]), 'B0050': win(b50), 'BVOL_REF': win(B.b_vol(Db, sref)['ret'].iloc[1:])}
    out = {}
    for X, b in bench.items():
        h = (jv.get('h') or {}).get(X) if isinstance(jv.get('h'), dict) else None
        d = (s_oos - b).to_numpy() + shift
        dt = ((s_oos - rfo) - (h if h is not None else 1.0) * (b - rfo)).to_numpy() + shift
        out[X] = {'D': {'d': d, 'dtilde': dt}}
    return out


CAND = {v: cand_for(jv) for v, jv in J['variants'].items()}
K = 20
gc = np.random.default_rng(7)
comp = {X: {'d': gc.normal(-0.0001, 0.006, (T, K)), 'dtilde': gc.normal(-0.0001, 0.006, (T, K))} for X in M.BENCHES}
FAM = [dict(name='famD', freq='D', window='oos', trial_ids=[f't{i}' for i in range(K)], in_N=[True] * K, versions=comp)]
PRE = dict(N=5676, N_upper=10741, V=0.25 / 252, B=10000, seed=1, alpha=0.05)


def run(judge=JJ, cand=CAND, fam=FAM, pre=PRE):
    t = time.time()
    try:
        o = M.p_adj_pipeline(judge, cand, fam, pre)
    except Exception as e:  # noqa
        return dict(error=f'{type(e).__name__}: {e}')
    return dict(status=o['status'], p_adj_final=o['p_adj_final'], p_adj_provisional=o['p_adj_provisional'], reasons=o['reasons'][:6],
                n_missing=o['n_missing'], variants=list(o['per_variant']), secs=round(time.time() - t, 1),
                per_variant={v: {X: dict(p_spa=r.get('p_spa'), p_bonf=r.get('p_bonf'), dsr_min=r.get('dsr_min'), p_adj=r.get('p_adj')) for X, r in pv.items()}
                             for v, pv in o['per_variant'].items()})


OUT = dict(judge_variants={v: dict(src=x['sigma_source'], sigma=x['sigma_star'], h=x['h']) for v, x in J['variants'].items()}, T=T)
OUT['P0_honest_complete'] = P0 = run()
OUT['P1_B_9999'] = run(pre=dict(PRE, B=9999))
OUT['P1b_B_1000_provisional_then_fed_to_judge'] = p1b = run(pre=dict(PRE, B=1000))
# 暫定的 p_adj_provisional 被手動回填 judge：judge 無從辨識來源，照樣給 final
pp = p1b.get('p_adj_provisional') or {}
if all(v is not None for v in pp.values()):
    jx = B.judge(s, TR0, TR1, OO0, OO1, declared_sigma=0.15, with_sensitivity=False, p_adj=pp)
    OUT['P1c_judge_accepts_provisional_padj'] = dict(final=jx['final'], verdict=jx['verdict'], p_adj_input=jx['p_adj_input'],
                                                     judge_records_padj_provenance=any('pipeline' in k for k in jx))
OUT['P2a_prereg_missing_V'] = run(pre={k: v for k, v in PRE.items() if k != 'V'})
OUT['P2b_cand_missing_dtilde'] = run(cand={v: {X: {'D': {'d': c[X]['D']['d']}} for X in c} for v, c in CAND.items()})
OUT['P2c_families_empty'] = run(fam=[])
nanc = copy.deepcopy(CAND); first = list(nanc)[0]; nanc[first]['BVOL']['D']['d'] = nanc[first]['BVOL']['D']['d'].copy(); nanc[first]['BVOL']['D']['d'][10] = np.nan
OUT['P2d_cand_NaN'] = run(cand=nanc)
OUT['P2e_alpha_0.10'] = run(pre=dict(PRE, alpha=0.10))
OUT['P2f_B_string'] = run(pre=dict(PRE, B='10000'))
OUT['P2g_N_negative'] = run(pre=dict(PRE, N=-5, N_upper=-5))
OUT['P2h_family_missing_one_version'] = run(fam=[dict(FAM[0], versions={k: v for k, v in comp.items() if k != 'BVOL_REF'})])
# 只提供部分 variant：(a) 候選缺一個 variant 的 excess；(b) 把 judge JSON 刪掉一個 variant
vs = list(CAND)
OUT['P3a_cand_missing_variant'] = run(cand={vs[0]: CAND[vs[0]]})
jpart = copy.deepcopy(JJ); jpart['variants'] = {vs[0]: jpart['variants'][vs[0]]}
OUT['P3b_judge_json_variant_deleted'] = run(judge=jpart, cand={vs[0]: CAND[vs[0]]})
jpart2 = copy.deepcopy(JJ); jpart2['variants'] = {vs[1]: jpart2['variants'][vs[1]]}
OUT['P3c_judge_json_other_variant_deleted'] = run(judge=jpart2, cand={vs[1]: CAND[vs[1]]})
# 候選 excess 與 judge 不綁定：整段加 5bp/日
OUT['P4_candidate_excess_shifted_5bp'] = run(cand={v: cand_for(J['variants'][v], shift=0.0005) for v in CAND})
# 帳本數字不綁定：prereg 填 N＝1
OUT['P5_prereg_N_1'] = run(pre=dict(PRE, N=1, N_upper=1))
# 族群灌假 trial_ids（加 10,741 欄極負的假欄 → n_missing 0；SPA p_c 不受極負欄影響）
OUT['P6_note'] = '假 trial_ids 以較小規模示範：N＝200、N_upper＝300、族群 20＋280 假欄'
Kf = 280
compf = {X: {t: np.column_stack([comp[X][t], np.full((T, Kf), -0.01) + gc.normal(0, 1e-4, (T, Kf))]) for t in ('d', 'dtilde')} for X in M.BENCHES}
FAMF = [dict(name='famD', freq='D', window='oos', trial_ids=[f't{i}' for i in range(K + Kf)], in_N=[True] * (K + Kf), versions=compf)]
OUT['P6a_small_ledger_honest_family'] = run(pre=dict(PRE, N=200, N_upper=300))
OUT['P6b_small_ledger_fake_trial_ids'] = run(fam=FAMF, pre=dict(PRE, N=200, N_upper=300))
# judge JSON 的 p_raw 被改小
jt = copy.deepcopy(JJ)
for v in jt['variants'].values():
    v['p_raw'] = {k: x * 0.01 for k, x in v['p_raw'].items()}
OUT['P7_judge_json_praw_tampered'] = run(judge=jt, pre=dict(PRE, N=200, N_upper=300))
OUT['P7_reference_untampered_same_ledger'] = OUT['P6a_small_ledger_honest_family']
json.dump(OUT, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1, default=float)
print(json.dumps(OUT, ensure_ascii=False, indent=1, default=float)[:30000])
