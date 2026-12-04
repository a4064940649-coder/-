#!/usr/bin/env python3
"""S115 驗證期（截止年 2021～2026-10）：凍結格只跑一次 → results.json。另報與 SURGE 的重疊與日報酬相關（訓練期 2016～2020 也報，描述用）。
python3 -I -B validate.py"""
import json, hashlib, sys
from pathlib import Path
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import numpy as np, pandas as pd
import s115lib as L

assert hashlib.sha256((H / 'PREREG.json').read_bytes()).hexdigest() == (H / 'PREREG.sha256').read_text().split()[0]
assert hashlib.sha256((H / 'FROZEN.json').read_bytes()).hexdigest() == (H / 'FROZEN.sha256').read_text().split()[0]
assert not (H / 'results.json').exists(), '驗證只跑一次'
F = json.loads((H / 'FROZEN.json').read_text(encoding='utf-8'))
assert hashlib.sha256((H / 's115lib.py').read_bytes()).hexdigest() == F['lib_sha256']
cell = F['frozen_cell']
D = L.load_panel(); R = L.load_revenue(); ext = L.deadline_exceptions(); wins = L.windows(D['idx']); idx = D['idx']

W, T = L.run_cell(D, R, ext, wins, cell, L.VALID)
s = L.summarize(W, T)
chk = dict(mean_gt0=s['mean_excess_net'] > 0, hit_ge60=s['hit'] >= 0.6, t_ge2=(s['t'] or -9) >= 2, drop_top5_gt0=s['drop_top5_mean_excess_net'] > 0)
verdict = '通過' if all(chk.values()) else '不通過'
print(cell, verdict, chk, {k: v for k, v in s.items() if k not in ('by_year',)})

# ---------- SURGE 重疊與相關 ----------
st = pd.read_csv(L.SURGE_TRADES, dtype={'code': str}, parse_dates=['ent_date', 'exit_date'])
held = {}
for r in st.itertuples():   # SURGE 持有：ent_date 開盤買 → exit_date 開盤賣；持有日＝[ent_date, exit_date)
    for t in idx[(idx >= r.ent_date) & (idx < r.exit_date)]:
        held.setdefault(t, set()).add(r.code)
nav = pd.read_csv(L.SURGE_NAV, parse_dates=['date']).set_index('date')
sr = nav['E0|W10_70'].pct_change(); e5 = nav['0050'].pct_change()


def overlap_and_corr(Tdf, label):
    if Tdf is None or len(Tdf) == 0:
        return {}
    A = D['adj']; O = D['open']; C = D['close_raw']
    mine_days = 0; both = 0; surge_days_in_win = 0; surge_in_mine = 0
    daily = {}
    for wlab, g in Tdf.groupby('window'):
        e = idx.get_loc(pd.Timestamp(g['entry'].iloc[0]))
        paths = []
        for r in g.itertuples():
            x = idx.get_loc(pd.Timestamp(r.exit))
            days = idx[e:x]
            if len(days) == 0:
                continue
            a0 = O[r.code].iloc[e] * A[r.code].iloc[e] / C[r.code].iloc[e]
            v = A[r.code].iloc[e:x].ffill().to_numpy() / a0
            paths.append(pd.Series(v, index=days))
            for t in days:
                if t < pd.Timestamp('2016-02-17'):
                    continue
                mine_days += 1
                both += r.code in held.get(t, ())
        if not paths:
            continue
        P = pd.concat(paths, axis=1).ffill()
        val = P.mean(axis=1)
        dr = val / val.shift(1).fillna(1.0) - 1
        for t, v in dr.items():
            daily[t] = v
        mine_set = set(g['code'])
        for t in P.index:
            if t < pd.Timestamp('2016-02-17'):
                continue
            hs = held.get(t, set()); surge_days_in_win += len(hs); surge_in_mine += len(hs & mine_set)
    ds = pd.Series(daily).sort_index()
    ds = ds[ds.index >= pd.Timestamp('2016-02-17')]
    j = pd.concat([ds.rename('m'), sr.rename('s'), e5.rename('e')], axis=1).dropna()
    o = dict(label=label, my_stock_days=mine_days, share_my_stock_days_also_in_SURGE=both / mine_days if mine_days else None,
             share_SURGE_stock_days_in_my_windows_also_mine=surge_in_mine / surge_days_in_win if surge_days_in_win else None,
             n_days_corr=int(len(j)), corr_daily=float(j['m'].corr(j['s'])) if len(j) > 10 else None,
             corr_daily_excess_vs_0050=float((j['m'] - j['e']).corr(j['s'] - j['e'])) if len(j) > 10 else None)
    codes = Tdf.assign(inS=[c in held.get(pd.Timestamp(en), set()) for c, en in zip(Tdf['code'], Tdf['entry'])])
    o['share_trades_held_by_SURGE_on_entry_day'] = float(codes['inS'].mean())
    o['note'] = 'SURGE 交易明細從 2016-02-17 起，之前的天數不計入重疊與相關。'
    return o


Wt, Tt = L.run_cell(D, R, ext, wins, cell, L.TRAIN)
ov = dict(valid=overlap_and_corr(T, 'valid'), train_2016_2020=overlap_and_corr(Tt, 'train'))
print(json.dumps(ov, ensure_ascii=False, indent=1))

# 原定義診斷（未扣成本；ev3 已看過此段，不是樣本外）
diag = []
for w in wins:
    if not (L.VALID[0] <= w['year'] <= L.VALID[1]):
        continue
    d = w['d']; e = d + 1; x = e + 20
    if x >= len(idx):
        continue
    M, y, pool = L.signal_at(D, R, ext, d)
    q5 = L.pick(D, y, d, 'Q5', False)
    def g(codes):
        r = []
        for k in codes:
            O, C, A = D['open'][k], D['close_raw'][k], D['adj'][k]
            if np.isfinite(O.iloc[e]) and np.isfinite(C.iloc[e]):
                a0 = O.iloc[e] * A.iloc[e] / C.iloc[e]
                ax = A.iloc[:x + 1].ffill().iloc[-1] if not np.isfinite(O.iloc[x]) else O.iloc[x] * A.iloc[x] / C.iloc[x]
                r.append(ax / a0 - 1)
        return float(np.mean(r))
    diag.append(dict(window=w['label'], q5_minus_pool_gross=g(q5) - g(list(y.index))))
dg = pd.Series([x['q5_minus_pool_gross'] for x in diag])

res = dict(frozen_cell=cell, spec=L.CELLS[cell]['text'], verdict=verdict, checks=chk, summary=s,
           windows=[{k: (round(v, 5) if isinstance(v, float) else v) for k, v in w.items()} for w in W],
           surge_overlap=ov, diag_original_Q5_minus_pool_gross=dict(windows=diag, mean=float(dg.mean()), t=L.tstat(dg), hit=float((dg > 0).mean())),
           note='驗證期 2021～2026 是 ev3 發現此現象的同一段資料；嚴格說不是樣本外。')
(H / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
T.to_csv(H / 'valid_trades.csv.gz', index=False)
for w in W:
    print(w['window'], w['n_bought'], round(w['port_net'] * 100, 2), round(w['e50'] * 100, 2), round(w['excess_net'] * 100, 2))
print('diag', dg.mean(), L.tstat(dg))
