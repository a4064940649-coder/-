#!/usr/bin/env python3
"""C4-E 前置 1：在 o10（o_pead_margin_surprise_low_attention）既有淨值上，依 BENCH-01 v1.5（benchmark/benchlib.py）算 B-VOL 對照。
只當描述、不進判定、不計試驗：不產生任何新策略報酬，只讀已存淨值與 BENCH-01 基準資料。
用法：cd research/tw_stock_selection && python3 -I -B agents/c4e/fix_pool/b_vol_desc.py > agents/c4e/fix_pool/b_vol_desc_fix_out.json
"""
import sys, json, math
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]   # D-123 fix_pool：多一層目錄
sys.path.insert(0, str(ROOT / 'benchmark'))
import numpy as np, pandas as pd
import benchlib as B

NAV = Path(__file__).resolve().parent / 'data/navs_pead.parquet'   # D-123：讀修正後淨值
d = pd.read_parquet(NAV)

TRAIN = ('2016-04-01', '2019-04-30')          # 挑選期組合窗（frozen_spec.txt L38）；(起, 迄]
OOS = ('2019-05-01', '2026-10-30')            # 樣本外組合窗（frozen_spec.txt L39）
SEGS = {'OOS': OOS, 'VAL': ('2019-05-01', '2023-12-31'), 'HOLD': ('2024-01-01', '2026-10-30')}


def rets(col):
    n = d[col].dropna()
    return n.pct_change().iloc[1:], n.index[0]


def small(m):
    keys = ('cagr', 'vol', 'sharpe', 'mdd_daily', 'mdd_monthend', 'n_loss_years', 'worst_year', 'pos12_share', 'years')
    return {k: m[k] for k in keys}


def cmp_block(s, b, rf, base):
    c = B.compare(s, b, rf, base)
    return dict(strategy=small(c['strategy']), bench=small(c['benchmark']),
                cagr_diff=c['strategy']['cagr'] - c['benchmark']['cagr'],
                mdd_daily_diff=c['strategy']['mdd_daily'] - c['benchmark']['mdd_daily'],
                sharpe_diff=c['sharpe_ann_diff'], lw_p_one=c['lw_p_one'], excess_t_hac=c['excess_t_hac'],
                vol_ratio=c['vol_ratio'], cond_W1=c['cond_sharpe'], cond_W2=c['cond_cagr'], cond_W3=c['cond_mdd'])


out = {'benchlib_sha256': B.file_sha256(ROOT / 'benchmark/benchlib.py'), 'nav_sha256': B.file_sha256(NAV), 'series': {}}
for col in ('MAIN|FULL|100w|GROW|normal', 'MAIN|FULL|100w|GROW|normal|j0', 'MAIN|FULL|100w|GROW|stress'):
    r, base0 = rets(col)
    Dfull = B.Data(base0)
    rf = pd.Series(Dfull.rf, index=Dfull.IDX)
    sig_star, ntr = B.sigma_star_from_returns(r, *TRAIN)
    s50_tr = B.sigma_0050(Dfull, *TRAIN)
    sref = B.sigma_ref(sig_star, s50_tr)
    bv = B.b_vol(Dfull, sig_star)['ret'].iloc[1:]
    bref = B.b_vol(Dfull, sref)['ret'].iloc[1:]
    b50 = B.b_0050(Dfull)['ret'].iloc[1:]
    res = dict(sigma_star=sig_star, n_train_days=ntr, sigma_0050_train=s50_tr, sigma_ref=sref, segs={})
    for lab, (a, z) in SEGS.items():
        w = lambda x: x[(x.index >= pd.Timestamp(a)) & (x.index <= pd.Timestamp(z))]
        so = w(r)
        cal = Dfull.IDX
        base = cal[int(np.searchsorted(cal.values, np.datetime64(so.index[0]), 'left')) - 1]
        res['segs'][lab] = {'vs_BVOL': cmp_block(so, w(bv), rf, base), 'vs_BVOL_REF': cmp_block(so, w(bref), rf, base),
                            'vs_B0050': cmp_block(so, w(b50), rf, base),
                            'branch': B.choose_branch(B.compare(so, w(bv), rf, base)['vol_ratio'], sig_star, s50_tr,
                                                      B.sigma_0050_preoos(Dfull, so.index[0]))[0]}
    # judge（唯一入口）只當描述：p_adj 未提供 → 必為「暫定」
    try:
        j = B.judge(r, TRAIN[0], TRAIN[1], OOS[0], OOS[1], strategy_start=r.index[0], strategy_sha256=B.series_sha256(r),
                    with_sensitivity=False)
        res['judge_descriptive'] = dict(verdict=j['verdict'], beat_provisional=j['beat_provisional'],
                                        variants={k: dict(branch=v['branch'], primary=v['primary'], failed=v['failed'],
                                                          sigma=v['sigma_star']) for k, v in j['variants'].items()},
                                        floors={k: (v.get('beat') if isinstance(v, dict) else v) for k, v in j['floors'].items()})
    except Exception as e:
        res['judge_descriptive'] = f'{type(e).__name__}: {e}'
    out['series'][col] = res


def conv(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    return str(o)


print(json.dumps(out, ensure_ascii=False, indent=1, default=conv))
