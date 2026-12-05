#!/usr/bin/env python3
"""S125 事後分析（驗證開封之後才做；不改判定、不換格）。寫 results_posthoc.json。
(a) 名單訊號日前 20 日漲幅 vs 股池；(b) 對照組：同股池「前 20 日漲幅最高 20 檔」、同樣抱 8 週——看集保訊號是不是只是動能；
(c) 換批時新舊名單重複率（主結果對重複名單也收全額成本）；(d) 去掉 2026 年；(e) 下市認列明細。"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s125lib as L

F = json.loads((L.HERE / 'FROZEN.json').read_text(encoding='utf-8'))
G = F['selected_cell']; c = L.CELLS[G]; H = c['H']; V = L.VALID
D = L.load_prices(V[1]); T = L.load_tdcc(V[1], D['codes']); sched = L.schedule(D, T)
picks, pools, info = L.build_picks(D, T, sched, G)
with np.errstate(invalid='ignore'):
    g = np.where(np.isfinite(D['C']) & np.isfinite(D['REF']), D['C'] / D['REF'], 1.0)
lg = np.cumsum(np.log(g), axis=0)
mom_picks, rows = [], []
for sc, pk, pl in zip(sched, picks, pools):
    if pk is None:
        mom_picks.append(None); continue
    s = sc['sig_row']; m = np.exp(lg[s] - lg[s - 20]) - 1
    pl = np.array(pl); order = pl[np.lexsort((D['codes'].to_numpy()[pl], -m[pl]))]
    mp = list(order[:L.TOPN]); mom_picks.append(mp)
    rows.append(dict(d=sc['d'], pick_mom20=float(np.mean(m[pk])), pool_mom20=float(np.mean(m[pl])), pick_mom_pctile=float(np.mean(pd.Series(m[pl], index=pl).rank(pct=True).reindex(pk))),
                     overlap_with_mom_top20=len(set(pk) & set(mp)) / L.TOPN))
R = pd.DataFrame(rows).set_index('d')
out = {'note': '事後分析；驗證已開封後才做；不改判定（不通過）、不換格。', 'cell': G}
for lab, w in (('train', L.TRAIN), ('valid', V)):
    x = R.loc[w[0]:w[1]]
    out[f'momentum_profile_{lab}'] = {k: float(x[k].mean()) for k in x.columns}
rb = L.simulate(D, sched, pools, H, cost_mult=0.0, n_slots=None)[0]
rs, trs, _ = L.simulate(D, sched, picks, H); rs0 = L.simulate(D, sched, picks, H, cost_mult=0.0)[0]
rm, _, _ = L.simulate(D, sched, mom_picks, H); rm0 = L.simulate(D, sched, mom_picks, H, cost_mult=0.0)[0]
e50 = L.e50_ret(D)
for lab, w in (('train', L.TRAIN), ('valid', V)):
    cs = lambda x: L.cut(x, w)
    out[f'momentum_control_{lab}'] = dict(S125_net=L.stats(cs(rs)), S125_gross=L.stats(cs(rs0)), MOM20_net=L.stats(cs(rm)), MOM20_gross=L.stats(cs(rm0)), pool_ew=L.stats(cs(rb)), e50=L.stats(cs(e50)),
                                          S125_vs_MOM20_month_net=L.month_t(cs(rs), cs(rm)), S125_vs_MOM20_month_gross=L.month_t(cs(rs0), cs(rm0)),
                                          MOM20_vs_pool_month_gross=L.month_t(cs(rm0), cs(rb)), corr_daily_excess=float((cs(rs0) - cs(rb)).corr(cs(rm0) - cs(rb))))
# 重複率
rep = []
for i in range(H, len(sched)):
    if picks[i] is not None and picks[i - H] is not None and sched[i]['d'] >= pd.Timestamp('2021-12-25'):
        rep.append(len(set(picks[i]) & set(picks[i - H])) / L.TOPN)
out['repeat_rate_same_tranche_valid'] = float(np.mean(rep))
out['repeat_cost_note'] = '主結果對重複名單也收來回成本（0.3% 滑價下約 1.19%）；重複率 × 每年 6.5 次換批 × 1.19% ≈ 可省的年化成本上限'
out['repeat_cost_saving_ann_upper'] = float(np.mean(rep) * (52 / H) * (L.COMM_B + L.COMM_S + L.TAX + 2 * L.SLIP_MAIN))
# 去掉 2026
r_, b_, e_ = L.cut(rs, V), L.cut(rb, V), L.cut(e50, V)
m = r_.index.year < 2026
out['valid_ex_2026'] = dict(S125_net=L.stats(r_[m]), pool_ew=L.stats(b_[m]), e50=L.stats(e_[m]), vs_pool_month=L.month_t(r_[m], b_[m]))
h1 = r_.index < '2024-06-01'
out['valid_halves'] = {'2022-01～2024-05': dict(S125=L.stats(r_[h1]), pool=L.stats(b_[h1]), e50=L.stats(e_[h1]), vs_pool_month=L.month_t(r_[h1], b_[h1])),
                       '2024-06～2026-10': dict(S125=L.stats(r_[~h1]), pool=L.stats(b_[~h1]), e50=L.stats(e_[~h1]), vs_pool_month=L.month_t(r_[~h1], b_[~h1]))}
dl = trs[trs.how == 'delisted']
out['delisted_writeoffs'] = [dict(code=x.code, ent=str(x.ent.date()), exit=str(x.exit.date()), net=float(x.net)) for x in dl.itertuples()]
(L.HERE / 'results_posthoc.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=0, default=str))
