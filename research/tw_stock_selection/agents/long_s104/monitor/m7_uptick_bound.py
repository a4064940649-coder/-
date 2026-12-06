#!/usr/bin/env python3
"""MON-25：平盤下不得放空的制度日期無法核對 → 做邊界測試：(a) 研究員日期；(b) 全期 2008～2026 每天都限制（最嚴）；
(c) 只限制 2008-01～2013-09-22（不含 2015、2020 兩段）；(d) 2008-01～2015-12-31 全部限制（假設 2013-09 開放日記錯、延到 2015 年底）。
報 20 條中位數：放空腿訓練／驗證／全期、2008／2011 段內、w0.3 全期年化差與 MDD 差、七段變淺段數，與 K1 判定（T、V1、V2、V3、F、B）。
沿用 m1_k1.py 前半。python3 -I -B m7_uptick_bound.py > m7_out.txt"""
import json
from pathlib import Path
H = Path(__file__).resolve().parent
src = (H / 'm1_k1.py').read_text(encoding='utf-8').split('# ---------------------------------------------------------------- 主程式')[0]
g = {'__file__': str(H / 'm1_k1.py'), '__name__': 'm1src'}
exec(compile(src, 'm1_k1_part1', 'exec'), g)
np, pd = g['np'], g['pd']; P = g['P']; IDX = g['IDX']; REF = g['REF']; LD3 = g['LD3']
RT = g['T'].surge_rt('B2')
ROWS = {s: g['build_rows'](RT, s, g['U']) for s in range(20)}
b3 = g['BASE']['v3']
SC = {'a_研究員日期': (('2007-01-01', '2013-09-22'), ('2015-08-25', '2015-12-31'), ('2020-03-19', '2020-06-30')),
      'b_全期都限制': (('2007-01-01', '2026-12-31'),),
      'c_只到2013-09-22': (('2007-01-01', '2013-09-22'),),
      'd_到2015年底': (('2007-01-01', '2015-12-31'), ('2020-03-19', '2020-06-30'))}
out = {}
for nm, spans in SC.items():
    ban = np.zeros(P.T, bool)
    for a, b in spans:
        ban |= (IDX >= pd.Timestamp(a)) & (IDX <= pd.Timestamp(b))
    LD = LD3.copy(); alt = np.where(np.isfinite(REF), np.maximum(LD3, REF - 1e-6), LD3); LD[ban] = alt[ban]
    E = [g['eval_path'](g['short_account'](ROWS[s], g['LU3'], LD)[0], b3) for s in range(20)]
    G = lambda *k: np.array(g['get'](E, *k))
    n = lambda v: int((v > 1e-12).sum())
    bm = {k: float(np.median(G('w0.3', 'bears_dM', k))) for k in g['BEARS']}
    o = dict(TR=float(np.median(G('short', 'TR', 'CAGR'))), VA=float(np.median(G('short', 'VA', 'CAGR'))), FULL=float(np.median(G('short', 'FULL', 'CAGR'))),
             b08=float(np.median(G('short_bears', '2008', 'seg_ret'))), b11=float(np.median(G('short_bears', '2011', 'seg_ret'))),
             dC=float(np.median(G('w0.3', 'FULL', 'dC'))), dM=float(np.median(G('w0.3', 'FULL', 'dM'))), bears_dM=bm,
             verdict=dict(T=bool(np.median(G('short', 'TR', 'CAGR')) > 0 and n(G('w0.3', 'TR', 'dS')) >= 14), V1=n(G('short', 'VA', 'CAGR')) >= 15,
                          V2=n(G('w0.3', 'VA', 'dS')) >= 15, V3=bool(np.median(G('w0.3', 'VA', 'dM')) >= -0.02),
                          F=bool(np.median(G('short', 'FULL', 'CAGR')) > 0 and n(G('w0.3', 'FULL', 'dS')) >= 15),
                          B=bool(sum(v > 1e-12 for v in bm.values()) >= 5 and sum(v > 1e-12 for k, v in bm.items() if k != '2008') >= 4)))
    out[nm] = o
    print(nm, {k: round(v * 100, 2) for k, v in o.items() if k not in ('bears_dM', 'verdict')}, '七段淺', {k: round(v * 100, 2) for k, v in bm.items()}, o['verdict'])
(H / 'm7_out.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
