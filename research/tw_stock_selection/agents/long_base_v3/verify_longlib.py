#!/usr/bin/env python3
"""LONG-BASE 核對：(1) 把 build_base_v3.py 四次執行的核對併成 base_check.json；(2) longlib 用原版基底算一次，對 s75 v3／v2 公布值與既有實作逐項比，寫 longlib_check.json。
用法：python3 -I -B verify_longlib.py（先跑完 build_base_v3.py 四種組合）"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
AG = HERE.parent; S75 = AG / 's75_continuous_2008_2026'
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(AG / 's135_hedge_switch'))
import longlib as LB
import s135lib as S5
L4 = S5.L4

# ---------------- (1) base_check.json
parts = {}
for m in ('v3', 'v2'):
    for c in ('strict', 'strict_x2'):
        f = HERE / f'_chk_{m}_{c}.json'
        parts[f'{m}|{c}'] = json.loads(f.read_text())
bc = dict(說明='build_base_v3.py 四次執行的核對。v3|strict：收盤淨值四捨五入到分與 nav_2008_2026_v3.csv.gz 的 V_BRIDGE 逐日差 0（記憶體與讀回檔都比）；全期年化／回撤／筆數與 results_v3.json 相同。'
             'v2|strict：與 S139 base_daily.csv.gz 各欄相對差 <5e-10（S139 寫檔只留 10 位有效數字）、旗標相同，且與 nav_2008_2026_v2.csv.gz 的 V_BRIDGE 逐日差 0。x2：成本 ×2（引擎 COSTS[strict_x2]，同 S139）。',
          pass_all=bool(parts['v3|strict']['pass'] and parts['v2|strict']['pass'] and parts['v2|strict_x2']['pass']), runs=parts)
(HERE / 'base_check.json').write_text(json.dumps(bc, ensure_ascii=False, indent=1, default=str))

# ---------------- (2) longlib 對公布值
out = {}
ok = []
def same(a, b, tol=1e-9):
    r = bool(abs(a - b) <= tol); ok.append(r); return r

for ver, rpath, ypath, navpath in (('v3', S75 / 'v3_2026-11-25_limit7/results_v3.json', S75 / 'v3_2026-11-25_limit7/yearly_v3.csv', S75 / 'v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'),
                                   ('v2', S75 / 'v2_2026-11-21/results_v2.json', S75 / 'v2_2026-11-21/yearly_v2.csv', S75 / 'v2_2026-11-21/nav_2008_2026_v2.csv.gz')):
    pub = json.loads(rpath.read_text())['versions']['V_BRIDGE']
    nav = LB.base_nav(ver); e = LB.e50_nav(ver)
    rep = LB.report(nav, n_trials=1)
    sg = rep['seg']
    o = {}
    o['全期年化_CAGR_cal'] = dict(longlib=sg['全期']['CAGR_cal'], 公布=pub['cagr'], same=same(sg['全期']['CAGR_cal'], pub['cagr']))
    o['全期年化_CAGR_245日'] = sg['全期']['CAGR']
    o['全期最大回撤'] = dict(longlib=[sg['全期']['maxDD'], sg['全期']['dd_peak'], sg['全期']['dd_trough'], sg['全期']['dd_recovered']],
                       公布=[pub['maxdd']['maxdd'], pub['maxdd']['peak'], pub['maxdd']['trough'], pub['maxdd']['recovered']],
                       same=same(sg['全期']['maxDD'], pub['maxdd']['maxdd'], 1e-12) and [sg['全期']['dd_peak'], sg['全期']['dd_trough'], sg['全期']['dd_recovered']] == [pub['maxdd']['peak'], pub['maxdd']['trough'], pub['maxdd']['recovered']])
    ok.append(o['全期最大回撤']['same'])
    o['2008～2015年中年化_CAGR_cal'] = dict(longlib=sg['2008-01～2015-06']['CAGR_cal'], 公布=pub['cagr_2008_2015H1'], same=same(sg['2008-01～2015-06']['CAGR_cal'], pub['cagr_2008_2015H1']))
    o['2019起年化_CAGR_cal'] = dict(longlib=sg['2019-01～2026-10']['CAGR_cal'], 公布=pub['cagr_since2019'], same=same(sg['2019-01～2026-10']['CAGR_cal'], pub['cagr_since2019']))
    o['期末淨值'] = dict(longlib=float(nav.iloc[-1]), 公布=pub['final_nav'], same=same(float(nav.iloc[-1]), pub['final_nav'], 1e-6))
    ce = LB.window(e, '2008-01', LB.END_MONTH)['CAGR_cal']
    o['0050全期年化'] = dict(longlib=ce, 公布=pub['cagr_0050'], same=same(ce, pub['cagr_0050'], 1e-7))
    yp = pd.read_csv(ypath).set_index('year')['V_BRIDGE']
    ydiff = max(abs(rep['yearly'][y] - yp[y]) for y in yp.index)
    o['逐年'] = dict(n_years=len(yp), max_abs_diff=ydiff, same=same(ydiff, 0, 1e-12))
    # 空頭段：對 s75lib.bear_block 的寫法（另寫一次，不 import s75lib 以免載入引擎）在公布的淨值檔上算
    pn = pd.read_csv(navpath, index_col=0, parse_dates=True)['V_BRIDGE']
    bb = {}
    for k, (a, b) in LB.BEARS.items():
        s = pn.loc[a:b]; ref = float((s / s.cummax() - 1).min())
        bb[k] = dict(longlib=rep['bears'][k]['mdd'], 公布淨值檔_s75寫法=ref, same=same(rep['bears'][k]['mdd'], ref, 1e-6))
    o['空頭段內跌幅'] = bb
    o['seg_brief'] = LB.brief(rep)
    out[ver] = o

# 空頭段函式對 s75 FINDINGS 公布數字（S75 原版淨值檔與 results.json）
orig = pd.read_csv(S75 / 'nav_2008_2026.csv.gz', index_col=0, parse_dates=True)['V_BRIDGE']
ob = json.loads((S75 / 'results.json').read_text())['versions']['V_BRIDGE']['bears']
bo = LB.bears(orig)
names = dict(zip(LB.BEARS, ob))
out['bears_vs_s75_FINDINGS'] = {k: dict(longlib=bo[k]['mdd'], s75_results=ob[names[k]]['strat'], window_same=list(LB.BEARS[k]) == ob[names[k]]['window'],
                                        same=same(bo[k]['mdd'], ob[names[k]]['strat'], 1e-6) and list(LB.BEARS[k]) == ob[names[k]]['window']) for k in LB.BEARS}
for k in out['bears_vs_s75_FINDINGS']:
    ok.append(out['bears_vs_s75_FINDINGS'][k]['window_same'])

# DSR／Sharpe／CAGR_245 對 S139（s134lib.metrics、dsr）：v2 基底、P1 與全期（同區間）
s139 = json.loads((AG / 's139_hedge_2008_2026/results.json').read_text())['seg']['strict']
rv2 = LB.report(LB.base_nav('v2'), n_trials=4191)
cmp = {}
for mine, theirs in (('2008-01～2015-06', 'P1_2008-01～2015-06（全新樣本外）'), ('全期', 'FULL_2008～2026')):
    a, b = rv2['seg'][mine], s139[theirs]['orig']
    cmp[mine] = {k: dict(longlib=round(a[k2], 6), S139=b[k], same=same(round(a[k2], 6), b[k], 2e-6)) for k, k2 in (('CAGR', 'CAGR'), ('sharpe', 'sharpe'), ('dsr', 'dsr'), ('vol', 'vol'), ('n_days', 'n_days'))}
    cmp[mine]['maxDD'] = dict(longlib=round(a['maxDD'], 6), S139=b['maxDD'], note='longlib 含基底日；S139 從段內第一筆報酬後起算，若段首日就下跌會差一點')
out['vs_S139_metrics_v2'] = cmp
r = LB.base_nav('v3').pct_change().dropna()
m = L4.metrics(r)
out['dsr_formula_vs_s134lib'] = dict(longlib=LB.dsr(m['sharpe'], m['n_days'], 4191, m['skew'], m['kurt']), s134lib=L4.dsr(m['sharpe'], m['n_days'], 4191, m['skew'], m['kurt'], 0.25))
out['dsr_formula_vs_s134lib']['same'] = same(out['dsr_formula_vs_s134lib']['longlib'], out['dsr_formula_vs_s134lib']['s134lib'], 1e-15)
out['pass_all'] = bool(all(ok))
out['n_checks'] = len(ok)
(HERE / 'longlib_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps({k: (v if k in ('pass_all', 'n_checks') else None) for k, v in out.items()}, ensure_ascii=False))
print(json.dumps(out['v3']['seg_brief'], ensure_ascii=False))
print(json.dumps(out['vs_S139_metrics_v2'], ensure_ascii=False))
print('base_check pass_all', bc['pass_all'])
