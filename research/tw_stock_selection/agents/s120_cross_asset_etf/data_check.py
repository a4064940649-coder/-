#!/usr/bin/env python3
"""S120 含息還原抽查 → data_check.json"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import s120lib as L
cal, pan = L.load_panel(L.ASSETS + ['006208', '00687B'])
out = {}
# 1. 0050 自建含息 vs 正式含息還原序列
adj = pd.read_csv(L.E50_TR, parse_dates=['date']).set_index('date')['adj']
mine = (1 + pan['0050'].r_cc.fillna(0)).cumprod()
j = pd.concat([mine, adj], axis=1, keys=['mine', 'off']).dropna()
ro, rm = j.off.pct_change().dropna(), j.mine.pct_change().dropna()
yrs = len(j) / 252
out['0050_vs_official_tr'] = {'range': [str(j.index[0].date()), str(j.index[-1].date())], 'max_abs_daily_diff': float((ro - rm).abs().max()),
    'n_days_diff_gt_1bp': int(((ro - rm).abs() > 1e-4).sum()),
    'cagr_mine_pct': round(100 * ((j.mine.iloc[-1] / j.mine.iloc[0]) ** (1 / yrs) - 1), 3), 'cagr_official_pct': round(100 * ((j.off.iloc[-1] / j.off.iloc[0]) ** (1 / yrs) - 1), 3)}
# 2. 事件表：參考價＝前收−配息；前收與日 K 一致
ev = pd.read_csv(L.HERE / 'etf_events.csv', dtype={'code': str}, parse_dates=['date'])
chk = {}
for c in L.ASSETS + ['006208', '00687B']:
    e = ev[(ev.code == c) & (ev.date <= L.DATA_END)]; p = pan[c]
    e = e[e.date >= p.index[0]]
    pc = p.close.shift(1).reindex(e.date).values
    chk[c] = {'n_events': int(len(e)), 'first': str(e.date.min().date()) if len(e) else None, 'last': str(e.date.max().date()) if len(e) else None,
              'sum_div': round(float(e.value.sum()), 3), 'prev_close_mismatch': int((np.abs(pc - e.prev_close.values) > 0.011).sum()),
              'ref_ne_prev_minus_div': int((np.abs(e.prev_close.values - e.value.values - e.ref_price.values) > 0.011).sum()),
              'max_gap_days_between_events': int(e.date.diff().dt.days.max()) if len(e) > 1 else None,
              'no_trade_days': int((~p.traded).sum()), 'first_day': str(p.index[0].date()), 'last_day': str(p.index[-1].date()),
              'max_abs_daily_tr_ret_pct': round(100 * float(p.r_cc.abs().max()), 2),
              'tr_cagr_pct': round(100 * (float((1 + p.r_cc.fillna(0)).prod()) ** (252 / len(p)) - 1), 2),
              'price_only_cagr_pct': round(100 * (float((p.close * p.fac.cumprod()).iloc[-1] / p.close.iloc[0]) ** (252 / len(p)) - 1), 2)}
out['events_check'] = chk
# 3. 兄弟檔互核（同指數）
def corr(a, b):
    x = pd.concat([pan[a].r_cc, pan[b].r_cc], axis=1).dropna(); m = (1 + x).groupby([x.index.year, x.index.month]).prod() - 1
    return {'monthly_corr': round(float(m.corr().iloc[0, 1]), 4), 'cagr_a_pct': round(100 * ((1 + x.iloc[:, 0]).prod() ** (252 / len(x)) - 1), 2),
            'cagr_b_pct': round(100 * ((1 + x.iloc[:, 1]).prod() ** (252 / len(x)) - 1), 2), 'from': str(x.index[0].date())}
out['sibling_0050_vs_006208'] = corr('0050', '006208'); out['sibling_00679B_vs_00687B'] = corr('00679B', '00687B')
out['notes'] = ['00646、00662、00635U 不配息（事件表 0 筆，合於基金性質：00646／00662 收益不分配、00635U 期貨 ETF）',
                '0050 於 2025-06-18 一拆四，已以 SPLITS 表還原', '配息視為除息日收盤再投入（實際發放約晚 1 個月，未模擬；未扣股利所得稅／二代健保）',
                '債券 ETF 配息來自上櫃除權息事件 otc_exright（官方日 K 倉庫），季配']
json.dump(out, open(L.HERE / 'data_check.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
