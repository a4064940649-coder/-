# -*- coding: utf-8 -*-
"""MON-49 疑點 1 補充：每個個股層級缺格段之後第一個觀測的 flag／ret（描述嚴重度）。
執行：python3 -I -B agents/data_monitor/mon49/mon49_doubt1_extra.py > agents/data_monitor/mon49/doubt1_extra_stdout.txt"""
import sys; sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon49')
from mon49_lib import *  # noqa
B = panel(2, ['close_raw', 'ret', 'flag'])
runs = pd.read_csv(OUT / 'doubt1_missing_runs.csv', dtype={'code': str}, parse_dates=['start', 'end'])
C = B['close_raw']
out = []
for r in runs.itertuples():
    s = C[r.code].dropna()
    pre = s.index[s.index < r.start]; aft = s.index[s.index > r.end]
    out.append((r.code, str(r.start.date()), str(r.end.date()), r.n, str(pre[-1].date()) if len(pre) else None, str(aft[0].date()) if len(aft) else None,
                B['flag'].at[aft[0], r.code] if len(aft) else np.nan, B['ret'].at[aft[0], r.code] if len(aft) else np.nan))
O = pd.DataFrame(out, columns=['code', 'start', 'end', 'run_len', 'prev_obs', 'next_obs', 'flag_next', 'ret_next'])
O.to_csv(OUT / 'doubt1_next_obs_after_hole.csv', index=False)
print('缺格段', len(O), '；段長分布：1 天', int((O.run_len == 1).sum()), '；2～5', int(O.run_len.between(2, 5).sum()), '；6～20', int(O.run_len.between(6, 20).sum()), '；>20', int((O.run_len > 20).sum()))
print('洞前無觀測（上市前即缺）', int(O.prev_obs.isna().sum()), '；洞後無觀測（之後一直缺／下市）', int(O.next_obs.isna().sum()))
k = O.dropna(subset=['next_obs'])
print('洞後第一個觀測 flag（依段）', k['flag_next'].value_counts(dropna=False).sort_index().to_dict())
print('洞後第一個觀測 flag（依缺格數加權）', k.groupby('flag_next')['run_len'].sum().to_dict())
print('洞後 ret 空', int(k['ret_next'].isna().sum()), '；|ret|>20%', int((k['ret_next'].abs() > 0.2).sum()))
f0 = k[k.flag_next == 0]
print('flag 0（跨洞報酬當一般日）段數', len(f0), '；其中段長 1', int((f0.run_len == 1).sum()), '；段長中位', float(f0.run_len.median()), '；|ret| 中位', round(float(f0.ret_next.abs().median()), 4), '；|ret|>10%', int((f0.ret_next.abs() > 0.10).sum()))
print('依洞後觀測年 × flag', k.groupby([k.next_obs.str[:4], 'flag_next']).size().unstack(fill_value=0).to_dict('index'))
# 洞後無觀測的段：面板序列提前結束（tsd 仍有成交）
T = tsd('2015-01', '2026-12', cols=('date', 'code', 'market', 'close', 'volume'))
T = T[(T['market'] == 'twse') & T['close'].notna() & (T['volume'] > 0)]
lastt = T.groupby('code')['date'].max()
e = O[O.next_obs.isna()].copy()
e['tsd_last'] = e['code'].map(lastt).dt.strftime('%Y-%m-%d')
e['panel_last'] = [str(C[c].dropna().index[-1].date()) if C[c].notna().any() else None for c in e['code']]
print('洞後無觀測段', len(e), '檔', e['code'].nunique(), '缺格', int(e['run_len'].sum()), '；panel 最後觀測年分布', pd.Series([str(x)[:4] for x in e['panel_last']]).value_counts().sort_index().to_dict())
print('  其中 tsd 最後成交日 ≥ 2025-09-24（面板 src4 期間仍在交易卻無列？）', int((e['tsd_last'] >= '2025-09-24').sum()))
print('  例', e.sort_values('run_len', ascending=False).head(8)[['code', 'start', 'end', 'run_len', 'panel_last', 'tsd_last']].values.tolist())
e.to_csv(OUT / 'doubt1_panel_ends_early.csv', index=False)
