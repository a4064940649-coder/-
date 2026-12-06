#!/usr/bin/env python3
"""S139 的 A（期貨避險，M|SOXMA_200|fut|1.0）與 C（轉現金對照）規則不改，換到 v3 基底重算；同時在 v2 基底（本資料夾 base_daily_v2*.csv.gz）重算一次，先核對與 S139 results.json 相同。
規則＝../s139_hedge_2008_2026/run_s139.py：S5.overlay2(base, tx, risk, dest, 'M', 1.0, '2008-01-03', '2026-10-22', cost_mult)；x2 基底配 cost_mult＝2。試驗數 4191（同 S139）。
台指期價格只在記憶體讀（s135lib.tx_frame）；輸出只有成績統計，沒有任何期貨價格。用法：python3 -I -B s139_on_v3.py → s139_on_v3.json"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(AG / 's135_hedge_switch'))
import longlib as LB
import s135lib as S5
t0 = time.time()
N_TRIALS = 4191; END = '2026-10-22'
b0 = LB.load_base('v3'); idx = b0.index
tx = S5.tx_frame(idx)
risk = S5.build_signal('SOXMA_200', idx)
assert risk.loc['2008-01-03':].notna().all()
NAV = {}; RUN = {}
for ver in ('v2', 'v3'):
    for cost, cm in (('strict', 1.0), ('x2', 2.0)):
        b = LB.load_base(ver, cost); assert b.index.equals(idx)
        NAV[(ver, cost, 'orig')] = b['navC']
        for cell, dest in (('A', 'fut'), ('C', 'cash')):
            o = S5.overlay2(b, tx, risk, dest, 'M', 1.0, '2008-01-03', END, cost_mult=cm)
            NAV[(ver, cost, cell)] = LB.nav_from_returns(o['ret'], 1e6, index=idx)
            RUN[f'{ver}|{cost}|{cell}'] = dict(n_switch=o['n_switch'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'], mean_hedge=o['mean_hedge'], minC=o['minC'])
REP = {f'{v}|{c}|{k}': LB.report(n, N_TRIALS) for (v, c, k), n in NAV.items()}

# ---- 核對：v2 基底上與 S139 results.json 相同（P1、全期：CAGR／Sharpe／DSR；逐年）
s139 = json.loads((AG / 's139_hedge_2008_2026/results.json').read_text())
chk = {}
for cost, sk in (('strict', 'strict'), ('x2', 'x2')):
    for cell in ('orig', 'A', 'C'):
        r = REP[f'v2|{cost}|{cell}']
        for mine, theirs in (('2008-01～2015-06', 'P1_2008-01～2015-06（全新樣本外）'), ('全期', 'FULL_2008～2026')):
            a, b = r['seg'][mine], s139['seg'][sk][theirs][cell]
            chk[f'{cost}|{cell}|{mine}'] = {k: bool(abs(round(a[k], 6) - b[k]) <= 2e-6) for k in ('CAGR', 'sharpe', 'dsr', 'vol')}
        yy = s139['yearly'][sk][cell]
        chk[f'{cost}|{cell}|yearly'] = bool(max(abs(round(r['yearly'][int(y)], 6) - v) for y, v in yy.items()) <= 2e-6)
for cell in ('orig', 'A', 'C'):
    chk[f'strict|{cell}|bears'] = bool(all(abs(round(REP[f'v2|strict|{cell}']['bears'][k]['mdd'], 6) - s139['bears'][k][cell]['mdd']) <= 2e-6 for k in LB.BEARS))
    chk[f'runs_same|{cell}'] = (cell == 'orig') or bool(all(abs(RUN[f'v2|strict|{cell}'][k] - s139['runs'][f'strict|{cell}']['full'][k]) < 1e-9 for k in ('n_switch', 'cost_sum', 'risk_frac', 'mean_hedge', 'minC')))
flat = [v for x in chk.values() for v in (x.values() if isinstance(x, dict) else [x])]
chk_pass = bool(all(flat))


def pp(x): return round(x * 100, 2)


def table(rep):
    return dict(seg={s: dict(CAGR=pp(x['CAGR']), maxDD=pp(x['maxDD']), sharpe=round(x['sharpe'], 3), calmar=round(x['calmar'], 3), dsr=round(x['dsr'], 4)) for s, x in rep['seg'].items()},
                train_valid={s: dict(CAGR=pp(x['CAGR']), maxDD=pp(x['maxDD']), sharpe=round(x['sharpe'], 3), calmar=round(x['calmar'], 3), dsr=round(x['dsr'], 4)) for s, x in rep['train_valid'].items()},
                bears={k: pp(x['mdd']) for k, x in rep['bears'].items()}, yearly={y: pp(v) for y, v in rep['yearly'].items()})


def dtab(ra, rb):
    d = LB.diff(ra, rb)
    r2 = lambda v: round(v, 2) if isinstance(v, float) else v
    return dict(seg={s: dict(CAGR_pp=r2(x['CAGR_pp']), maxDD_pp=r2(x['maxDD_pp']), sharpe=round(x['sharpe'], 3), calmar=round(x['calmar'], 3)) for s, x in d['seg'].items()},
                train_valid={s: dict(CAGR_pp=r2(x['CAGR_pp']), maxDD_pp=r2(x['maxDD_pp']), sharpe=round(x['sharpe'], 3), calmar=round(x['calmar'], 3)) for s, x in d['train_valid'].items()},
                bears_pp={k: r2(v) for k, v in d['bears_pp'].items()})


out = dict(說明='S139 A（放空台指期，M|SOXMA_200|fut|1.0）與 C（轉現金）規則不改，套在 LONG-BASE 的 v3（主口徑）與 v2（敏感度）基底；成績由 longlib 計算（年化 245 日；maxDD 含段前基底日）。'
              '單位：CAGR／maxDD／段內跌幅／逐年＝%；差＝百分點。試驗數 4191（同 S139）、Sharpe 變異數 0.25。',
           n_trials=N_TRIALS, check_v2_equals_S139=dict(pass_=chk_pass, n_items=len(flat), detail=chk), runs=RUN,
           tables={k: table(r) for k, r in REP.items()},
           A_minus_orig={f'{v}|{c}': dtab(REP[f'{v}|{c}|A'], REP[f'{v}|{c}|orig']) for v in ('v2', 'v3') for c in ('strict', 'x2')},
           C_minus_orig={f'{v}|{c}': dtab(REP[f'{v}|{c}|C'], REP[f'{v}|{c}|orig']) for v in ('v2', 'v3') for c in ('strict', 'x2')},
           v3_minus_v2={f'{c}|{k}': dtab(REP[f'v3|{c}|{k}'], REP[f'v2|{c}|{k}']) for c in ('strict', 'x2') for k in ('orig', 'A', 'C')})


# S139 判定式（K1：MDD 淺 ≥5pp；K2：CAGR 差 ≥ −3pp；K3：Calmar 較高），在 v3 上照算（只是報告，不改 S139 結論）
def judge(ver, cost, seg, cell='A'):
    o, a = REP[f'{ver}|{cost}|orig']['seg'][seg], REP[f'{ver}|{cost}|{cell}']['seg'][seg]
    k1 = (a['maxDD'] - o['maxDD']) * 100 >= 5.0; k2 = (a['CAGR'] - o['CAGR']) * 100 >= -3.0; k3 = a['calmar'] > o['calmar']
    return dict(mdd_shallower_pp=round((a['maxDD'] - o['maxDD']) * 100, 2), cagr_diff_pp=round((a['CAGR'] - o['CAGR']) * 100, 2), calmar=[round(o['calmar'], 3), round(a['calmar'], 3)],
                K1=bool(k1), K2=bool(k2), K3=bool(k3), all=bool(k1 and k2 and k3))


out['judge_S139_rule'] = {f'{v}|{c}|{cell}|{s}': judge(v, c, s, cell) for v in ('v2', 'v3') for c in ('strict', 'x2') for cell in ('A', 'C') for s in ('2008-01～2015-06', '全期')}
out['runtime_s'] = round(time.time() - t0, 1)
(HERE / 's139_on_v3.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print('check v2==S139', chk_pass, len(flat), [k for k, v in chk.items() if (not all(v.values()) if isinstance(v, dict) else not v)])
for k in ('v3|strict|orig', 'v3|strict|A', 'v3|strict|C', 'v2|strict|A', 'v3|x2|orig', 'v3|x2|A'):
    print(k, json.dumps(out['tables'][k]['seg'], ensure_ascii=False))
    print('   tv', json.dumps(out['tables'][k]['train_valid'], ensure_ascii=False))
    print('   bears', json.dumps(out['tables'][k]['bears'], ensure_ascii=False))
print('A-orig v3', json.dumps(out['A_minus_orig']['v3|strict'], ensure_ascii=False))
print('A-orig v2', json.dumps(out['A_minus_orig']['v2|strict'], ensure_ascii=False))
print('A-orig v3 x2', json.dumps(out['A_minus_orig']['v3|x2']['seg'], ensure_ascii=False))
print('v3-v2 A', json.dumps(out['v3_minus_v2']['strict|A'], ensure_ascii=False))
print('judge', json.dumps({k: v for k, v in out['judge_S139_rule'].items() if '|A|' in k}, ensure_ascii=False))
print('runs', json.dumps({k: v for k, v in RUN.items() if 'A' in k}, ensure_ascii=False))
print('yearly A v3', out['tables']['v3|strict|A']['yearly'])
print('yearly orig v3', out['tables']['v3|strict|orig']['yearly'])
