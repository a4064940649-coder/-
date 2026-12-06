#!/usr/bin/env python3
"""DATA-05 part B：缺口格（上市中但 s75 連續面板 MK=0、沒價格）對 SURGE 選股的影響估計。不跑回測、不改任何檔。
做法：用 s75lib 原樣載入連續面板與 SURGE（V_BRIDGE、V_MASK，shift=0），在每個訊號列 k：
  o_ma＝實際可選名單（股池 & SURGE 有值 & 還原收盤 > 60 日均線）依 SURGE 由大到小；
  對每一檔缺口股（gap_list.csv 中 k 當天在上市期間、但 MK≠1）若 SURGE 有值，算它插進 o_ma 的名次 r（＝o_ma 中分數比它高的檔數）。
  r < 10 → 「可能入選」（上限：它的 60 日均線、20 日報酬>10% 條件無法檢查，因為沒有價格）；
  r < 20 → 會把原本第 20 名擠出前 20（E0 出場門檻）；若被擠出的那檔當時正持有 → 多一筆出場。
  另外估「實際會入選的機率」：同月 o_ma 前 10 名中通過 20 日報酬 > 10% 的比例 × 全體股池 SURGE 前 10 名中有 MA60 的比例。
python3 -I -B impact.py → impact_by_month.csv、impact.json"""
import sys, json, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
sys.path.insert(0, str(AG / 's75_continuous_2008_2026'))
import s75lib as K                                           # noqa: E402

gap = pd.read_csv(HERE / 'gap_list.csv', dtype={'code': str})
gap = gap[gap['s75_missing_pre2015'] > 0]
P, U = K.load_cont()
ci = {c: j for j, c in enumerate(P.COLS)}
SEAM = int(np.searchsorted(P.IDX.values, np.datetime64('2015-01-05')))
GJ = {}
for _, r in gap.iterrows():
    j = ci.get(r['code'])
    s = int(np.searchsorted(P.IDX.values, np.datetime64(r['list_date'])))
    e = int(np.searchsorted(P.IDX.values, np.datetime64(r['end_date']), side='right')) - 1
    GJ[r['code']] = (j, s, e)
trades = pd.read_csv(AG / 's75_continuous_2008_2026/trades.csv.gz', dtype={'code': str})

rows = []; summ = {}; MON = []
for ver, rule in K.VERSIONS.items():
    F, RT = K.surge(P, rule)
    S, av = RT['S'], RT['av']
    tv = trades[trades['version'] == ver]
    sgv = K.signal(P, U, RT, 0)
    real = {x['k']: x for x in sgv['info']}
    for m in S.index:
        k = av[m]
        if k not in real or k >= SEAM:
            continue
        s = S.loc[m].to_numpy()
        s = K.cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[k]
        o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
        so = s[o_ma]
        # 入選機率的經驗估計
        top_all = np.flatnonzero(fin)[np.argsort(-s[fin], kind='stable')][:10]
        p_ma = float(P.F_MA60[k][top_all].mean()) if len(top_all) else np.nan
        pool = o_ma[:10]
        p_r20 = float((P.RET20[k][pool] > 0.10).mean()) if len(pool) else np.nan
        held = set(tv[(tv['ent_t'] <= k) & (tv['exit_t'] > k)]['code'])
        # 月層級：缺口股進前 20 的期望檔數（× p_ma）→ 原本第 (20−g)～20 名被擠出；其中持有中的檔數＝可能多出的出場
        g_s = [S.loc[m].get(c, np.nan) for c, (j, s0, e0) in GJ.items()
               if s0 <= k <= e0 and not (j is not None and P.MK[k, j] == 1)]
        g_s = np.array([x for x in g_s if np.isfinite(x)])
        n_top20 = int(sum((so > x).sum() < 20 for x in g_s)); n_top10 = int(sum((so > x).sum() < 10 for x in g_s))
        g_exp = n_top20 * (p_ma if np.isfinite(p_ma) else 0)
        gi = int(round(g_exp))
        disp = [str(P.COLS[x]) for x in o_ma[max(0, 20 - gi):min(20, len(o_ma))]] if gi else []
        MON.append(dict(version=ver, month=str(m), sig_date=str(P.IDX[k].date()), n_ma=len(o_ma), n_tgt_real=len(real[k]['targets']),
                        n_gap_listed=len(g_s), n_gap_top10=n_top10, n_gap_top20=n_top20, p_ma=p_ma, p_r20=p_r20,
                        exp_entries=n_top10 * (p_ma if np.isfinite(p_ma) else 0) * (p_r20 if np.isfinite(p_r20) else 0),
                        exp_top20=g_exp, held_now=len(held), held_displaced=sum(c in held for c in disp), displaced=' '.join(disp)))
        for c, (j, s0, e0) in GJ.items():
            if not (s0 <= k <= e0):
                continue
            if j is not None and P.MK[k, j] == 1:
                continue
            sv = S.loc[m].get(c, np.nan) if c in S.columns else np.nan
            if not np.isfinite(sv):
                rows.append(dict(version=ver, month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), code=c, surge=np.nan, rank=np.nan,
                                 n_ma=len(o_ma), top10=False, top20=False, pushes_out='', pushed_held=False, p_ma=p_ma, p_r20=p_r20))
                continue
            r = int((so > sv).sum())
            out_code = str(P.COLS[o_ma[19]]) if (r < 20 and len(o_ma) >= 20) else ''
            rows.append(dict(version=ver, month=str(m), k=int(k), sig_date=str(P.IDX[k].date()), code=c, surge=float(sv), rank=r, n_ma=len(o_ma),
                             top10=r < 10, top20=r < 20, pushes_out=out_code, pushed_held=out_code in held, p_ma=p_ma, p_r20=p_r20))
    del F, RT, S, sgv; gc.collect()

D = pd.DataFrame(rows)
D.to_csv(HERE / 'impact_by_month.csv', index=False, encoding='utf-8-sig')
for ver in K.VERSIONS:
    d = D[D['version'] == ver]; f = d[d['surge'].notna()]
    t10 = f[f['top10']]
    exp_entries = float((t10['p_ma'] * t10['p_r20']).sum())
    summ[ver] = dict(gap_stock_months=int(len(d)), with_surge=int(len(f)), n_codes=int(d['code'].nunique()),
                     months=int(d['month'].nunique()), top10_cases=int(len(t10)), top10_months=int(t10['month'].nunique()),
                     top10_codes=sorted(t10['code'].unique().tolist()), expected_entries=round(exp_entries, 2),
                     top20_cases=int(f['top20'].sum()), pushed_held_exit_cases=int(f['pushed_held'].sum()),
                     months_with_pushed_held=int(f[f['pushed_held']]['month'].nunique()),
                     by_year=f.assign(y=f['month'].str[:4]).groupby('y').agg(cases=('code', 'size'), top10=('top10', 'sum'), top20=('top20', 'sum'),
                                                                           pushed_held=('pushed_held', 'sum')).astype(int).to_dict('index'),
                     top10_list=t10[['month', 'code', 'surge', 'rank', 'n_ma', 'p_ma', 'p_r20']].round(3).to_dict('records'))
M = pd.DataFrame(MON); M.to_csv(HERE / 'impact_month_level.csv', index=False, encoding='utf-8-sig')
for ver in K.VERSIONS:
    mm = M[M['version'] == ver]
    summ[ver]['month_level'] = dict(exp_entries=round(float(mm['exp_entries'].sum()), 2), exp_top20_insertions=round(float(mm['exp_top20'].sum()), 2),
        held_displaced_exits=int(mm['held_displaced'].sum()), months_with_displacement=mm.loc[mm['held_displaced'] > 0, 'month'].tolist(),
        months_with_top10=mm.loc[mm['n_gap_top10'] > 0, 'month'].tolist())
real_tr = trades[(trades['ent_date'] < '2015-01-05')].groupby('version').size().to_dict()
real_0809 = trades[(trades['ent_date'] < '2010-01-01')].groupby('version').size().to_dict()
out = dict(summary=summ, real_trades_entered_before_2015=real_tr, real_trades_entered_2008_2009=real_0809)
(HERE / 'impact.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
