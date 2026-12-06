#!/usr/bin/env python3
"""MON-53 任務 4／5 補充（自寫；只 import 凍結程式 mix05lib；v2 程式只以子程序黑盒呼叫）。python3 -I -B -W ignore mon53_endcheck2.py
(1) 各年底 tE：「tE 無價、之前 20 日內有價、之後復牌」的上市股（＝截在 tE 會被當下市的停牌股）有幾檔；其中被 M3／M4／C_SEL（1 年窗、完整資料）在 tE 持有的有幾檔。
(2) 延伸面板情境（acceptance B 與窗末效應的真實例）：現有 panel_cs 到 2026-10-30、innov 只到 10-22；在 scratchpad 建一份 innov 以 False 補到 10-30 的快取
    （panel_cs、e50_ohlc 以符號連結指向原檔），
    (a) 子程序跑 acceptance_check.py（黑盒）→ 觀察 A（END＝10-22）能否載入；
    (b) 自己以凍結引擎載入 END＝10-30，重跑 M3、M4、C_SEL（T0＝2007-12-31），與 nav_hist.csv.gz 比對 ≤10-22（＝acceptance B 的內容）。
輸出：endcheck2_halted.csv、endcheck2_stdout.txt（tee）。"""
import sys, gzip, subprocess
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
OUT = RS / 'agents/data_monitor/mon53'
MIX5 = RS / 'agents/mix05'
sys.path.insert(0, str(MIX5))
import mix05lib as M  # noqa: E402
L = M.L; MX = M.MX; SL = MX.SL
CACHE0 = Path(SL.CACHE)
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon53_ext1030')

# ---------------- (1)
D = L.load_real(); IDX = D['IDX']; has = D['has']
P = MX.prepare(D); SC = L.sel_scores(P)
g = L.regime_daily(D['E50C']); h = M.held_regime(g, M.complete_month_end_pos(IDX, 0))
ye = pd.Series(np.arange(len(IDX)), index=IDX).groupby(IDX.year).max()
rows = []
for Y in range(2009, 2026):
    t = int(ye[Y]); s = IDX[int(ye[Y - 1])]
    H = [j for j in range(has.shape[1]) if (not has[t, j]) and has[max(0, t - 20):t, j].any() and has[t + 1:, j].any()]
    held = {}
    for nm, W in (('M3', M.CELLS['M3']), ('M4', M.CELLS['M4']), ('C_SEL', M.C_SEL)):
        tr = M.simulate_from(D, P, SC, W, h, start=s)['trades']
        hj = set(int(x.j) for x in tr.itertuples() if x.t_in <= t < x.t_out)
        held[nm] = sorted(D['COLS'][j] for j in hj & set(H))
    rows.append(dict(year=Y, tE=str(IDX[t].date()), n_halted_at_tE=len(H), halted_codes=' '.join(D['COLS'][j] for j in H[:30]),
                     held_M3=' '.join(held['M3']), held_M4=' '.join(held['M4']), held_C_SEL=' '.join(held['C_SEL'])))
hd = pd.DataFrame(rows); hd.to_csv(OUT / 'endcheck2_halted.csv', index=False)
print(hd[['year', 'tE', 'n_halted_at_tE', 'held_M3', 'held_M4', 'held_C_SEL']].to_string(index=False))
# 2026-10-22（歷史面板最後一日）停牌股：面板延伸到 10-30 才看得出是否復牌
print(f"\n2026-10-22 當日無價、前 20 日有價的上市股：{[D['COLS'][j] for j in range(has.shape[1]) if (not has[-1, j]) and has[-21:-1, j].any()]}")
del D, P, SC

# ---------------- (2) 延伸快取
SCR.mkdir(parents=True, exist_ok=True)
for f in ('panel_cs.npz', 'e50_ohlc.csv'):
    if not (SCR / f).exists():
        (SCR / f).symlink_to(CACHE0 / f)
with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
    pidx = z['IDX']
with np.load(CACHE0 / 'innov.npz', allow_pickle=False) as z:
    A = z['A']; extra = len(pidx) - A.shape[0]
    if not (SCR / 'innov.npz').exists():
        np.savez_compressed(SCR / 'innov.npz', A=np.vstack([A, np.zeros((extra, A.shape[1]), A.dtype)]), IDX=pidx, COLS=z['COLS'], codes=z['codes'], names=z['names'])
print(f'\n延伸快取：panel_cs {len(pidx)} 日（到 {str(pidx[-1])[:10]}）、innov 補 {extra} 日 False → {SCR}')
e50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
acc_out = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon53/acceptance_ext1030.json')
if acc_out.exists():
    acc_out.unlink()
p = subprocess.run(['python3', '-I', '-B', '-W', 'ignore', 'forward/acceptance_check.py', '--panel-cache', str(SCR), '--e50', str(e50), '--out', str(acc_out)],
                   cwd=MIX5, capture_output=True, text=True)
tail = [x for x in (p.stdout + p.stderr).splitlines() if x.strip()][-4:]
print(f'(a) acceptance_check（黑盒，延伸快取）rc {p.returncode}；JSON 產生 {acc_out.exists()}；輸出末行：' + ' ｜ '.join(tail))

SL.CACHE = SCR; SL.END = MX.END = pd.Timestamp('2026-10-30')
D = L.load_real(); IDX = D['IDX']
P = MX.prepare(D); SC = L.sel_scores(P)
g = L.regime_daily(D['E50C']); h = M.held_regime(g, M.complete_month_end_pos(IDX, 0))
ref = pd.read_csv(gzip.open(MIX5 / 'nav_hist.csv.gz', 'rt'), index_col='date', parse_dates=['date'])
for nm, W in (('M3', M.CELLS['M3']), ('M4', M.CELLS['M4']), ('C_SEL', M.C_SEL)):
    r = L.simulate(D, P, SC, W, h)
    nav = r['nav'].round(4)
    d = (nav.reindex(ref.index) - ref[nm]).abs()
    nz = d[d > 0]
    tr = r['trades']
    print(f'(b) END＝2026-10-30 的 {nm} 與 nav_hist（≤10-22）：差異日數 {len(nz)}、最大差 {d.max():.4f} 元、第一個差異日 {nz.index[0].date() if len(nz) else "-"}；'
          f'10-22 淨值 新 {nav.loc["2026-10-22"]:.0f}／舊 {ref.loc["2026-10-22", nm]:.0f}')
