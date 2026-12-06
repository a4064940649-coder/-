#!/usr/bin/env python3
"""MON-03：抽 5 項「原研究期間 88 項全同」。用自寫 recalc.simulate（不 import 原程式）在原期間 2016-10-05 起跑，
和原 S119 results_train.json／results.json 直接比（不經 verify_orig）。只輸出指標。"""
import json, math, runpy
import pandas as pd
M = runpy.run_path('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/recalc.py', run_name='lib')
O = '/home/user/-/research/tw_stock_selection/agents/s119_tx_trend_filter/'
rt = json.load(open(O + 'results_train.json')); rv = json.load(open(O + 'results.json'))
TR = ('2016-10-01', '2021-12-31'); VA = ('2022-01-01', '2026-10-31')
def met(r, per):
    x = r[(r.index >= per[0]) & (r.index <= per[1]) & (r.index <= '2026-10-05')]
    eq = (1 + x).cumprod(); dd = (eq / eq.cummax() - 1).min()
    return {'n': len(x), 'CAGR': round(eq.iloc[-1] ** (245 / len(x)) - 1, 4), 'sharpe': round(x.mean() / x.std() * math.sqrt(245), 4), 'maxDD': round(dd, 4)}
cl = M['simulate']('close', start='2016-10-05'); op = M['simulate']('open_tx', start='2016-10-05'); bh = M['simulate']('close', bh=True, start='2016-10-05')
picks = [('train G1 close CAGR', met(cl, TR)['CAGR'], rt['grids']['G1_MA20_LF']['close']['CAGR']),
         ('valid G1 close sharpe', met(cl, VA)['sharpe'], rv['frozen_result']['close']['sharpe']),
         ('train G1 open maxDD', met(op, TR)['maxDD'], rt['grids']['G1_MA20_LF']['open']['maxDD']),
         ('valid G1 open CAGR', met(op, VA)['CAGR'], rv['frozen_result']['open']['CAGR']),
         ('valid BH sharpe', met(bh, VA)['sharpe'], rv['bh_tx']['sharpe'])]
out = [{'item': a, 'monitor': b, 'orig_results': c, 'abs_diff': round(abs(b - c), 5)} for a, b, c in picks]
out.append({'n_days_train_valid_monitor': [met(cl, TR)['n'], met(cl, VA)['n']], 'orig': [rt['grids']['G1_MA20_LF']['close']['n_days'], rv['frozen_result']['close']['n_days']]})
json.dump(out, open('/home/user/-/research/tw_stock_selection/agents/long_s119/monitor/orig_check_out.json', 'w'), ensure_ascii=False, indent=1)
for o in out: print(o)
