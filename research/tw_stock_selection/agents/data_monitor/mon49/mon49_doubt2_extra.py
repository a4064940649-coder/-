# -*- coding: utf-8 -*-
"""MON-49 疑點 2 補充：src 3 對官方偏離 >10% 的格（依檔起訖）、尺度段邊界日報酬。
需先跑 mon49_doubts.py（讀 doubt2_src3_daily_vs_official.csv.gz）。
執行：python3 -I -B agents/data_monitor/mon49/mon49_doubt2_extra.py > agents/data_monitor/mon49/doubt2_extra_stdout.txt"""
import sys; sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/data_monitor/mon49')
from mon49_lib import *  # noqa
B = panel(2, ['close_raw', 'ret', 'flag', 'src'])
T = tsd('2024-02', '2025-10'); T = T[T.market == 'twse'].set_index(['date', 'code'])
S = B['src']; C = B['close_raw']
s3 = S.stack().dropna(); s3 = s3[s3 == 3]
v = C.stack().dropna().reindex(s3.index); t = T['close'].reindex(s3.index); r = v / t
big = r[(r - 1).abs() > 0.10]
df = pd.DataFrame({'ratio': big}); df['code'] = df.index.get_level_values(1); df['date'] = df.index.get_level_values(0)
print('>10% 格依檔：起訖日、比值範圍')
for c, g in df.groupby('code'):
    print(f'  {c}: {len(g)} 格 {g.date.min().date()}～{g.date.max().date()} 比值 {g.ratio.min():.3f}～{g.ratio.max():.3f}')
E = pd.read_csv(OUT / 'doubt2_src3_daily_vs_official.csv.gz', dtype={'code': str})
print('尺度段（>10% 連續段）起點與段後第一格：v2 報酬 vs 官方（tsd 收盤／前一觀測日 tsd 收盤×F−1）')
for c, g in df.groupby('code'):
    st, en = str(g.date.min().date()), str(g.date.max().date())
    x = E[E.code == c].sort_values('date')
    a = x[x.date == st]; b = x[x.date > en].head(1)
    for lab, y in [('起點', a), ('段後', b)]:
        for q in y.itertuples():
            flag = '  ←差>3pp' if abs(q.ret_v2 - q.ret_official) > 0.03 else ''
            print(f'  {c} {lab} {q.date}: v2 {q.ret_v2:.4f} flag {q.flag_v2} 官方 {q.ret_official:.4f}{flag}')
