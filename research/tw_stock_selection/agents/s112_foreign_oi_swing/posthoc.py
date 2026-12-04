#!/usr/bin/env python3
"""S112 事後診斷（驗證之後才寫，不改判定）：
(1) 為什麼探索稿（tw_rule_edges/tx_signal_strategies.py）的數字比本研究好：它用 pos=訊號.shift(1) × 同契約 close-to-close，
    等於訊號日 t 收盤就上車（拿到 t 收盤→t+1 開盤的隔夜跳空），但法人資料 15:00 才公布、日盤 13:45 已收，這是前視。
    這裡把「合法：t+1 開盤進出」與「探索稿口徑：t 收盤進出」的毛報酬並列（全部無成本），分訓練／驗證／全期。
(2) 各格毛報酬（無成本）與 TX、0050 的對照。
輸出 results_posthoc.json。用法：python3 -I -B posthoc.py"""
import sys, json
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s112lib as L
import run_s112 as R

S = R.setup(); P = S['P_tx']
cc = P['C'] / P['Cprev'] - 1
wins = {'train': (S['start'], R.TRAIN_END), 'validation': (R.VAL_START, R.VAL_END), 'full': (S['start'], R.VAL_END)}
out = {'note': '全部是事後診斷，不參與判定；毛報酬＝不扣成本，年化＝日均×252。', 'timing_bias': {}, 'gross_by_cell': {}}
for s in L.SIGNALS:
    legal = L.run_tx(S['tgt_tx'][s].fillna(0).astype(float), P, 0, 0)['gross']
    illegal = S['sig'][s].reindex(P.index).astype(float).shift(1).fillna(0) * cc
    o = {}
    for w, (a, b) in wins.items():
        x, y = legal.loc[a:b], illegal.loc[a:b]
        o[w] = dict(legal_next_open=dict(ann_mean=round(float(x.mean() * 252), 4), sharpe=round(float(x.mean() / x.std() * 252 ** .5), 3)),
                    explore_close_t=dict(ann_mean=round(float(y.mean() * 252), 4), sharpe=round(float(y.mean() / y.std() * 252 ** .5), 3)))
    out['timing_bias']['A_' + s] = o
Rall = R.run_all(S)
for k, df in Rall.items():
    out['gross_by_cell'][k] = {w: round(float(df.loc[a:b, 'gross'].mean() * 252), 4) for w, (a, b) in wins.items()}
# 隔夜跳空（t 收盤→t+1 開盤，同契約）依訊號日狀態分組：前視口徑多拿的就是這段
on = P['O'] / P['Cprev'] - 1
for s in L.SIGNALS:
    sg = S['tgt_tx'][s]
    out.setdefault('overnight_gap_by_signal_bp', {})[s] = {w: dict(on=round(float(on.loc[a:b][sg.loc[a:b] == 1].mean() * 1e4), 2), off=round(float(on.loc[a:b][sg.loc[a:b] == 0].mean() * 1e4), 2))
                                                         for w, (a, b) in wins.items()}
(R.HERE / 'results_posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1))
