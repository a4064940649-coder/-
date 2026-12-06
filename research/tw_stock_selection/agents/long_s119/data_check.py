#!/usr/bin/env python3
"""LONG-S119 資料檢查（寫 PREREG 之前；只看日期、缺值、與原研究行情的一致性，不算任何策略或買進持有報酬）。
python3 -I -B data_check.py → data_check.json（不含任何原始期貨價格）"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import ls119lib as X
L = X.L

tx, tw, mk = X.build()
out = {}
out['calendar'] = {'first': str(mk.dates[0].date()), 'last': str(mk.dates[-1].date()), 'n_days': int(len(mk.dates)),
                   'n_days_from_sim_start': int((mk.dates >= pd.Timestamp(X.SIM_START)).sum())}
twd = set(tw.index); txd = set(tx['date'])
out['calendar']['taiex_days_without_tx_2007_2026'] = sorted(str(d.date()) for d in twd - txd)
out['calendar']['tx_days_without_taiex_2007_2026'] = sorted(str(d.date()) for d in txd - twd)
b = X.LB.load_base('v3')
out['calendar']['base_days_not_in_sim_calendar'] = sorted(str(d.date()) for d in set(b.index) - set(mk.dates))
out['calendar']['sim_days_not_in_base(>=2008-01-02)'] = sorted(str(d.date()) for d in set(mk.dates[mk.dates >= pd.Timestamp(X.SIM_START)]) - set(b.index))
# 最後交易日：fsp vs 契約最後一筆資料日
last_seen = tx.groupby('contract')['date'].max()
ex = X.fsp_expiry()
cmp = [(c, str(ex[c].date()), str(last_seen[c].date())) for c in last_seen.index if c in ex.index and ex[c] <= pd.Timestamp(X.END)]
out['expiry'] = {'contracts_expired_in_window': len(cmp), 'fsp_ne_last_seen': [x for x in cmp if x[1] != x[2]],
                 'weekday_counts(2=週三)': pd.Series([pd.Timestamp(x[1]).weekday() for x in cmp]).value_counts().to_dict()}
out['held_contract'] = {'rolls_total': int(mk.roll.sum()), 'rolls_from_2008': int(mk.roll[mk.dates >= pd.Timestamp(X.SIM_START)].sum()),
                        'fallbacks': {k: (len(v), v[:20]) for k, v in mk.fallback.items()},
                        'nan_after_fallback_from_2008': int(np.isnan(mk.c[mk.dates > pd.Timestamp(X.SIM_START)]).sum() + np.isnan(mk.pc[mk.dates > pd.Timestamp(X.SIM_START)]).sum())}
# 與原研究行情（chijiun all_contracts）重疊期逐日比對持有契約的開收
try:
    near, allc = L.load_tx()
    mo = L.Market(near, allc)
    j = pd.DataFrame({'H': mo.H, 'pc': mo.pc, 'o': mo.o, 'c': mo.c}, index=mo.dates)
    k = pd.DataFrame({'H': [h.replace('TX', 'TX') for h in mk.H], 'pc': mk.pc, 'o': mk.o, 'c': mk.c}, index=mk.dates)
    jj = j.join(k, lsuffix='_orig', rsuffix='_new', how='inner').iloc[1:]
    jj = jj[jj.index <= pd.Timestamp('2026-10-05')]
    out['vs_original_s119_data'] = {'overlap_days': int(len(jj)), 'held_contract_same_days': int((jj['H_orig'] == jj['H_new']).sum()),
                                    'pc_maxabs': float((jj['pc_orig'] - jj['pc_new']).abs().max()), 'open_maxabs': float((jj['o_orig'] - jj['o_new']).abs().max()),
                                    'close_maxabs': float((jj['c_orig'] - jj['c_new']).abs().max()),
                                    'days_any_diff': int(((jj['pc_orig'] - jj['pc_new']).abs() + (jj['o_orig'] - jj['o_new']).abs() + (jj['c_orig'] - jj['c_new']).abs() > 0).sum()),
                                    'orig_calendar_days_not_in_new': sorted(str(d.date()) for d in set(mo.dates) - set(mk.dates) if d <= pd.Timestamp(X.END))[:20]}
except Exception as e:  # 原資料不在時只記錄
    out['vs_original_s119_data'] = {'error': repr(e)}
out['signal'] = {g: {'nan_from_2008': int(np.isnan(X.pos_array(tw, mk, g)[mk.dates >= pd.Timestamp(X.SIM_START)]).sum())} for g in L.GRIDS}
tw2 = pd.read_csv(L.TAIEX, parse_dates=['date']); tw2 = tw2[(tw2['date'] >= '2007-01-01') & (tw2['date'] <= X.END)]
gaps = tw2['date'].sort_values().diff().dt.days
out['taiex'] = {'rows_2007_2026': int(len(tw2)), 'max_gap_days': int(gaps.max()), 'nonpositive_close': int((tw2['close'] <= 0).sum())}
out['open_switch'] = {'date': X.OPEN_SWITCH, 'note': 'long_base_v3 的 e50O 與 e50C 第一次不同的交易日（2015 年第一個交易日）'}
out['sha256'] = {'fut_daily_TX.csv.gz': X.sha(X.TXF), 'fsp_index_futures.csv.gz': X.sha(X.FSP), 'taiex_twii.csv': X.sha(L.TAIEX)}
(HERE / 'data_check.json').write_text(json.dumps(L.rnd(out), ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1, default=str)[:6000])
