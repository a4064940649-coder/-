# MON-45：產業 PIT 表的 PIT 程度與 AI−NE 敏感度。自寫。執行：python3 -I -B mon45_pit.py
src = open('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon45/mon45_recompute.py').read().split('# ---------------- 描述')[0]
exec(src)
import re
def obs_date(s):
    if s.startswith('人工推定') or s.startswith('代碼前兩碼') or s.startswith('無資料'):
        return pd.Timestamp('2100-01-01')
    if '2026-10' in s and '2023-07-03' in s:
        return pd.Timestamp('2023-07-03')     # 官方 2023-07-03 調整生效日（由 2026-10 清單得知，日期本身為官方生效日）
    if '2026-10' in s:
        return pd.Timestamp('2026-10-01')
    m = re.search(r'(\d{4}-\d{2}-\d{2})', s)
    return pd.Timestamp(m.group(1))
T['obs'] = T['source'].map(obs_date)
print('PIT 表列數', len(T), '來源類別：'); print(T['source'].str[:14].value_counts().to_string())
qq = q.merge(T[['code', 'start', 'obs']], on=['code', 'start'])
qq['strict'] = qq['date'] >= qq['obs']
for pn, a in [('2019_2026', '2019-01-01'), ('main', '2023-12-07')]:
    z = qq[(qq['date'] >= a) & qq['grp'].isin(['AI', 'NE'])]
    print(pn, 'AI/NE 成分股日', len(z), '其中「當日已觀測到產業別」比例', round(z['strict'].mean(), 4))
    print('  非 PIT 股日依來源：', z.loc[~z['strict'], 'grp'].value_counts().to_dict())
def sd(df):
    out = {}
    for gname in ['AI', 'NE']:
        a = df[df['grp'] == gname].groupby('date').agg(g=('g', 'mean'), i=('i', 'mean'), n=('code', 'size'))
        a = a[a['n'] >= 10]
        out[gname] = a['g'] ** 2 / (a['g'] ** 2 + a['i'] ** 2)
    x = (out['AI'] - out['NE']).dropna()
    return x
full = sd(qq)
strict = sd(qq[qq['strict']])
for pn, a in [('2019_2026', '2019-01-01'), ('main', '2023-12-07'), ('2015_2018', '2015-02-01')]:
    b = '2018-12-31' if pn == '2015_2018' else '2026-12-04'
    f = full[(full.index >= a) & (full.index <= b)]; s = strict[(strict.index >= a) & (strict.index <= b)]
    print(pn, 'share_diff 平均：全部', round(f.mean(), 4), '只用當日已觀測', round(s.mean(), 4), '天數', len(f), len(s))
