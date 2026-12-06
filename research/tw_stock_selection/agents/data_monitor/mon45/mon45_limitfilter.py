# MON-45：漲跌幅剔除規則（u23lib.add_metrics：|g|>ln(1+lim+0.5%) 或 |r|>ln(1+lim+0.5%)+0.001）在對數空間不對稱的影響。自寫。
# 執行：python3 -I -B mon45_limitfilter.py
src = open('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon45/mon45_recompute.py').read().split('# ---------------- 描述')[0]
exec(src)
lim2 = np.where(px['date'] < pd.Timestamp('2015-06-01'), 0.075, 0.105)
bad_r = (px['g'].abs() > np.log1p(lim2)) | (px['r'].abs() > np.log1p(lim2) + 0.001)       # 研究員口徑
# 對稱（簡單報酬）口徑：開盤或收盤對 ref 漲跌超過 lim+0.5%
lo = np.log(1 - lim2); hi = np.log1p(lim2)
bad_s = (px['g'] > hi) | (px['g'] < lo) | (px['r'] > hi + 0.001) | (px['r'] < lo - 0.001)
print('研究員口徑剔除', int(bad_r.sum()), '對稱口徑剔除', int(bad_s.sum()), '只被研究員口徑剔除', int((bad_r & ~bad_s).sum()))
x = px[bad_r & ~bad_s]
print('只被研究員口徑剔除者：g<0 或 r<0 的比例', float(((x['g'] < 0) | (x['r'] < 0)).mean()))
for cd in ['2330', '0050']:
    y = px[(px['code'] == cd) & bad_r]
    print(cd, '研究員口徑剔除日：'); print(y[['date', 'open', 'close', 'ref', 'g', 'r']].assign(open_ret=np.exp(y['g']) - 1, close_ret=np.exp(y['r']) - 1).to_string(index=False))
    y2 = px[(px['code'] == cd) & bad_s]
    print(cd, '對稱口徑剔除日：', list(y2['date'].dt.date.astype(str)))
# 對 2330／0050 主基準窗 share、ln_rng 平均與主期描述的影響
for cd in ['2330', '0050']:
    a = finish(px[(px['code'] == cd) & ~bad_r][['date', 'g', 'i', 'r', 'rng']])
    b = finish(px[(px['code'] == cd) & ~bad_s][['date', 'g', 'i', 'r', 'rng']])
    for nm, s in [('研究員', a), ('對稱', b)]:
        m = s[(s['date'] >= B0)]
        mm = s[(s['date'] >= '2019-01-01')]
        print(cd, nm, '主基準窗 n', len(m), 'share', round(m['share'].mean(), 4), 'ln_rng', round(m['ln_rng'].mean(), 4),
              '| 2019-2026 跳空變異占比', round(mm['g'].var() / mm['r'].var(), 4), 'VR', round(mm['i'].var() / mm['g'].var(), 4))
# 全上市（AI/NE 成分候選）2019+ 被研究員口徑多剔的股日
z = px[(px['date'] >= '2019-01-01') & bad_r & ~bad_s]
print('2019+ 只被研究員口徑剔除的股日', len(z), '日數', z['date'].nunique())
print(z.groupby('date').size().sort_values(ascending=False).head(10).to_string())
