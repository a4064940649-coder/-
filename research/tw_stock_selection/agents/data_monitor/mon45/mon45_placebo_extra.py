# MON-45：placebo 兩項敏感度（自寫）：(1) ln_rvc 在假斷點也「不跨斷點」（與正式評估同口徑）時的 q95；
# (2) 重疊窗：只取互不重疊的假斷點子集合（3m 每 3 個月、6m 每 6 個月，各起點位移）時 q95 的變動範圍。
# 執行：python3 -I -B mon45_placebo_extra.py
src = open('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon45/mon45_recompute.py').read().split('# ---------------- 描述')[0]
exec(src)
src2 = open('/home/user/-/research/tw_stock_selection/agents/data_monitor/mon45/mon45_recompute.py').read()
exec(src2[src2.index('# ---------------- OLS + Newey-West'):src2.index('tr = {}')])
exec(src2[src2.index('def test('):src2.index('zb = norm.ppf')])
zb = norm.ppf(1 - 0.05 / 11)
rows = []
for hid, ser, y, sg, did, wins in H:
    for w in wins:
        mo = 3 if w == '3m' else 6
        c = cal[(cal >= '2018-01-01') & (cal <= MAXD)]
        firsts = [f for f in pd.Series(c, index=c).groupby([c.year, c.month]).first()
                  if f + pd.DateOffset(months=mo) - pd.Timedelta(days=1) <= MAXD]
        t_seg, t_base = [], []
        for f in firsts:
            end = f + pd.DateOffset(months=mo) - pd.Timedelta(days=1)
            df = S[ser][(S[ser]['date'] >= f - pd.DateOffset(years=3)) & (S[ser]['date'] <= end)].copy()
            # 依正式口徑：ln_rvc 在斷點兩側分段計算（H5 的控制是加權指數的 ln_rvc）
            if ser == 'AI_minus_NE':
                tx_ = S['TAIEX'][(S['TAIEX']['date'] >= f - pd.DateOffset(years=3)) & (S['TAIEX']['date'] <= end)].copy()
                v = pd.Series(np.nan, index=tx_.index)
                for m in [tx_['date'] < f, tx_['date'] >= f]:
                    v[m] = rvc(tx_.loc[m, 'r'])
                df = df.drop(columns='ln_rvc').merge(tx_[['date']].assign(ln_rvc=v.values), on='date')
            else:
                v = pd.Series(np.nan, index=df.index)
                for m in [df['date'] < f, df['date'] >= f]:
                    v[m] = rvc(df.loc[m, 'r'])
                df['ln_rvc'] = v
            b, se, tv = test(df, y, f - pd.DateOffset(years=3), f, end, did=did)
            b0, se0, tv0 = test(S[ser], y, f - pd.DateOffset(years=3), f, end, did=did)
            t_seg.append(sg * tv); t_base.append(sg * tv0)
        t_seg, t_base = np.array(t_seg), np.array(t_base)
        ok = np.isfinite(t_base)
        q_sub = []
        for off in range(mo):
            idx = np.arange(off, len(t_base), mo)
            v = t_base[idx]; v = v[np.isfinite(v)]
            if len(v) >= 8:
                q_sub.append(float(np.quantile(v, 0.95)))
        rows.append(dict(cell=f'{hid}_{w}', n=int(ok.sum()), q95_base=float(np.quantile(t_base[ok], 0.95)),
                         q95_seg=float(np.nanquantile(t_seg, 0.95)), rate_seg_at_frozen_thr=None,
                         q95_nonoverlap_min=min(q_sub), q95_nonoverlap_max=max(q_sub), n_nonoverlap=int(len(t_base) / mo)))
out = pd.DataFrame(rows)
FZ = json.load(open(R + 'agents/new10/placebo_frozen.json'))
out['thr_frozen'] = [FZ['cells'][c]['threshold_t'] for c in out['cell']]
out = out.drop(columns='rate_seg_at_frozen_thr')
out.to_csv(OUT + 'placebo_extra.csv', index=False, float_format='%.4f')
print(out.round(3).to_string(index=False))
