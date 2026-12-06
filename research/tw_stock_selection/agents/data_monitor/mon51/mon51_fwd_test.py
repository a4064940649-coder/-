#!/usr/bin/env python3
"""MON-51 forward_eval.evaluate 合成資料測試（只呼叫研究員 make_synth 合成資料；不讀真實價格；不寫 agents/mix05/）。
python3 -I -B -W ignore mon51_fwd_test.py > fwd_test_stdout.txt
目的：可評估條件 E1～E3 是否只取決於市場路徑（不取決於格的成績）、是否隨評估日單調、判定在不同評估日能否翻轉（＝延期規則需「鎖定」）、資料結束日的彈性。"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
MIX5 = Path(__file__).resolve().parent.parent.parent / 'mix05'
sys.path.insert(0, str(MIX5))
import forward_eval as FE  # noqa: E402  （研究員程式；只用合成資料測試）
M = FE.M; L = FE.L
D = L.make_synth()
IDX = D['IDX']
print(f'合成資料 {IDX[0].date()}～{IDX[-1].date()}；起點 2023-12-29（同研究員 --synthetic）')
rows = []
for ed in ('2024-06-28', '2024-12-31', '2025-06-30', '2025-12-31', '2026-06-30', '2026-09-30', '2026-10-31'):
    R = FE.evaluate(D, ed, start='2023-12-29', tracker=None, interim=False)
    for c in ('M3', 'M4'):
        x = R['cells'][c]
        rows.append(dict(eval_date=ed, window_end=R['window']['end'], n_days=R['window']['n_days'], cell=c, n_switch=x['n_switch'], nonbull=R['n_nonbull_decisions'],
                         e50_mdd=R['e50']['mdd'], **{f'E_{k}': v for k, v in x['evaluable'].items()}, **{k: v for k, v in x['K'].items()},
                         sharpe=x['strict']['sharpe'], sharpe_e50=R['e50']['sharpe'], verdict=x['verdict'], overall=R['overall']))
        print(f"  評估日 {ed}（窗末 {R['window']['end']}、{R['window']['n_days']} 日）{c}：切換 {x['n_switch']}、非多頭月底 {R['n_nonbull_decisions']}、0050 MDD {R['e50']['mdd']*100:.1f}%；"
              f"E {x['evaluable']}；K {x['K']} → {x['verdict']}（整體 {R['overall']}）")
df = pd.DataFrame(rows); df.to_csv(Path(__file__).resolve().parent / 'fwd_test_results.csv', index=False)
for c in ('M3', 'M4'):
    x = df[df.cell == c]
    mono = all((x[f'E_{k}'].astype(int).diff().fillna(0) >= 0).all() for k in ('E1', 'E2', 'E3'))
    print(f'  {c}：E1～E3 隨評估日單調（一旦成立不再失效）{mono}；判定序列 {list(x.verdict)}')
print(f"  評估日 2026-10-31 而資料只到 {IDX[-1].date()}：assert 通過（同月即可），窗末 {df[df.eval_date=='2026-10-31'].window_end.iloc[0]}——評估日與資料結束日之間有操作彈性")
# E 條件是否只取決於市場路徑：同一 h 下，M3 與 M4 的切換次數由 h 決定，與股票報酬無關 → 把股價擾動後重算 E
D2 = dict(D); rng = np.random.default_rng(7)
for k in ('O', 'C'):
    A = D[k].copy(); A[:] = A * rng.uniform(0.9, 1.1, A.shape); D2[k] = A
R1 = FE.evaluate(D, '2025-12-31', start='2023-12-29'); R2 = FE.evaluate(D2, '2025-12-31', start='2023-12-29')
for c in ('M3', 'M4'):
    print(f"  股價擾動（0050 不變）：{c} E 前 {R1['cells'][c]['evaluable']} 後 {R2['cells'][c]['evaluable']}；切換 {R1['cells'][c]['n_switch']}→{R2['cells'][c]['n_switch']}；"
          f"Sharpe {R1['cells'][c]['strict']['sharpe']:.3f}→{R2['cells'][c]['strict']['sharpe']:.3f}")
# 首次進場不算切換
r = M.simulate_from(D, FE.MX.prepare(D), L.sel_scores(FE.MX.prepare(D)), M.CELLS['M3'], M.held_regime(L.regime_daily(D['E50C']), M.complete_month_end_pos(IDX, 0)), start='2023-12-29')
t0 = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp('2023-12-29'))))
print(f"  首次進場（{IDX[t0+1].date()}）不在 swlog：{bool(len(r['swlog']) == 0 or int(r['swlog']['t'].iloc[0]) > t0 + 1)}；swlog 第一筆 {IDX[int(r['swlog']['t'].iloc[0])].date() if len(r['swlog']) else None}")
