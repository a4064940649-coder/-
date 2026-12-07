#!/usr/bin/env python3
"""【示範、不計入結論】mtlib 在既有資料上的示範計算（GOV-02）。

目的只在示範函式怎麼接既有檔案、並交叉核對 mtlib 與既有題目自己算的數字；
本檔任何輸出都不是對任何策略的新顯著性判定，不得引用為結論（判定屬各題自己的評估）。
只讀既有檔；輸出 governance/test/demo_results.json。
用法：python3 -I -B research/tw_stock_selection/governance/demo_mtlib.py
"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent / 'agents'
sys.path.insert(0, str(HERE))
import mtlib as M  # noqa: E402

out = dict(label='示範、不計入結論（DEMO ONLY — NOT A FINDING）')

# 1) o5 長歷史族群 2,319 條（主策略訊號窗超額報酬）的有效獨立試驗數
fm = pd.read_csv(AG / 'o_main_spa_breaks/data/family_members.csv')
ids = fm.loc[fm.F_long, 'member_id'].tolist()
fe = pd.read_parquet(AG / 'o_main_spa_breaks/data/family_excess.parquet', columns=ids)
X = fe.to_numpy(float)
cov_rows = np.isfinite(X).all(1)
Xc = X[cov_rows]
e = M.effective_n(Xc, cluster_threshold=0.7)
e9 = M.effective_n(corr=M.corr_pairwise(Xc), cluster_threshold=0.9)
out['o5_F_long_effective_n'] = dict(members=len(ids), windows_complete=int(cov_rows.sum()), **e, clusters_at_0p9=e9['clusters'],
                                    compare_o5_findings='o5 報告：Li-Ji 161、Nyholt 1,358（W_long）',
                                    note='窗數（' + str(int(cov_rows.sum())) + '）遠小於成員數時，相關矩陣秩 ≤ 窗數，特徵值法只能當下界參考')

# 2) MIX-02：143 格（日淨值 → 月報酬）上的 PBO、有效數、雙口徑 DSR（對照 MIX-02 自己的 K5 PBO 0.255／DSR 0.044）
nav = pd.read_csv(AG / 'mix02/nav_main.csv.gz', index_col=0, parse_dates=True)
cells = [c for c in nav.columns if not (c.startswith('REF_') or c in ('E50', 'WF_stitched') or c.endswith('__x2'))]
me = nav[cells].resample('ME').last()
mr = me.pct_change().iloc[1:]
win = mr.loc['2008-01':'2019-03'].dropna(axis=1, how='any')
pb = M.pbo_cscv(win.to_numpy(), S=16)
pb.pop('logits')
mr_full = mr.dropna(axis=1, how='any')
v, k = M.var_sr_from_trials(mr_full.to_numpy())
srs = (mr_full.mean() / mr_full.std(ddof=1)).sort_values()
best = srs.index[-1]
sr, sk, ku, T = M.moments(mr_full[best].to_numpy())
eN = M.effective_n(mr_full.to_numpy())
rep = M.dsr_dual_report(sr, T, n_full=4766, var_sr=v, skew=sk, kurt=ku, n_eff=eN['participation'], periods_per_year=12)
out['mix02_demo'] = dict(cells_used=len(cells), pbo_window_cells=int(win.shape[1]), pbo=pb, var_sr_monthly=v, trials_for_var=k,
                         best_full_period_cell='（不具名，示範用：全期月 Sharpe 最高格）', effective_n=eN, dsr_dual=rep,
                         compare='MIX-02 自算 K5 PBO 0.255（136 格、同期間、同切法）；差異來自格子篩選口徑（本示範未套 MIX-02 的合格格條件）',
                         caution='全期月 Sharpe 最高格是事後挑的；本示範只為展示雙口徑並列格式，不構成判定')
(HERE / 'test').mkdir(exist_ok=True)
(HERE / 'test/demo_results.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding='utf8')
print(json.dumps(out, ensure_ascii=False, default=float)[:3000])
