#!/usr/bin/env python3
"""S149 資料檢查（不算任何訊號策略報酬、不算任何依訊號分組的報酬）：正式 E0 重建；隔夜／盤中拆解的有效日、無效日、鎖死日、上櫃事件補值筆數；
除權息日與減資日的隔夜報酬處理是否正確（用參考價 vs 單純用前收）；on＋id 與引擎含息日報酬是否一致；各格每個換股日股池大小、名單檔數、
名單月間留存、上櫃占比、與 SURGE 名單重疊、主版本與 KEEP 版名單重疊、訊號間等級相關。python3 -I -B data_check.py"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s149lib as L
from s149lib import s10lib, stlib, cslib
H = Path(__file__).resolve().parent
P, UA, UT, RT = L.load()
FU = L.OI(P)
out = dict(P0=[P.T, P.N, str(P.IDX[-1].date())], counts=FU.cnt)
S0 = s10lib.make_signal_s10(P, UT, RT, shift=0)
nav, lg, st = L.sim(P, S0, UT)
lastb = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
out['E0'] = dict(since2019=stlib.cagr(nav, lastb('2019-01-01'), P.IDX[-1]), full=stlib.cagr(nav, P.IDX[P.t0], P.IDX[-1]), maxdd=stlib.maxdd(nav, P.IDX[P.t0], P.IDX[-1]),
                 n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
assert abs(out['E0']['since2019'] - L.TARGET['since2019']) < 1e-12 and out['E0']['n_closed'] == L.TARGET['n_closed'] and out['E0']['n_all'] == L.TARGET['n_all']
assert out['E0']['full'] == L.TARGET['full'] and out['E0']['maxdd'] == L.TARGET['maxdd'], 'E0 非逐位相同'
surge = {x['k']: set(np.flatnonzero(S0['sig'][x['k']])) for x in S0['info']} if 'info' in S0 else {int(k): set(np.flatnonzero(S0['sig'][k])) for k in np.flatnonzero(S0['sig'].any(axis=1))}

# ---- 拆解一致性與事件日處理
C, O = np.asarray(P.C, float), np.asarray(P.O, float)
has = np.isfinite(C) & (C > 0)
CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
prevC = np.vstack([np.full((1, P.N), np.nan), CF[:-1]])
v = FU.valid_keep
with np.errstate(invalid='ignore', divide='ignore'):
    tot = FU.on_raw + FU.id_raw
    d_eng = np.abs(tot - np.log1p(P.R))
    naive_on = np.log(O / prevC)
m_tw = v & FU.tw
out['identity'] = dict(twse_valid_days=int(m_tw.sum()), twse_max_abs_diff_vs_engine_R=float(np.nanmax(d_eng[m_tw])), twse_n_diff_gt_1e9=int((d_eng[m_tw] > 1e-9).sum()),
                       tpex_valid_days=int((v & FU.tp).sum()), tpex_n_diff_gt_1e9_vs_engine_R=int((d_eng[v & FU.tp] > 1e-9).sum()),
                       note='上櫃差異＝本題補了參考價的日子（引擎在這些日子把日報酬記成 0 或用前收）')
ev_tw = cslib.load_twt49u(); di = {d: i for i, d in enumerate(pd.DatetimeIndex(P.IDX))}; ci = {c: j for j, c in enumerate(P.COLS)}
e = ev_tw[ev_tw['code'].isin(ci) & ev_tw['date'].isin(di)]
EVT = np.zeros((P.T, P.N), bool); EVT[e['date'].map(di).to_numpy(), e['code'].map(ci).to_numpy()] = True
EVT &= FU.tw
rd = cslib.load_reduce(); rd = rd[rd['code'].isin(ci) & rd['date'].isin(di)]
EVR = np.zeros((P.T, P.N), bool); EVR[rd['date'].map(di).to_numpy(), rd['code'].map(ci).to_numpy()] = True
EVR &= FU.tw


def desc(mask, nm):
    m = mask & has & np.isfinite(O) & (O > 0)
    a, b = FU.on_raw[m], naive_on[m]
    a = a[np.isfinite(a)]; b = b[np.isfinite(b)]
    return dict(n=int(m.sum()), n_valid=int((mask & v).sum()), on_ref_median_pct=float(np.median(a) * 100), on_ref_mean_pct=float(a.mean() * 100),
                on_naive_prevclose_median_pct=float(np.median(b) * 100), on_naive_prevclose_mean_pct=float(b.mean() * 100),
                open_within_10pct_of_ref=float((np.abs(np.expm1(a)) <= 0.1001).mean()), open_within_10pct_of_prevclose=float((np.abs(np.expm1(b)) <= 0.1001).mean()))


out['event_days'] = dict(twse_exright=desc(EVT, 'tw'), twse_reduce=desc(EVR, 'twr'), tpex_events=desc(FU.EV, 'tp'),
                         all_valid_nonevent=desc(v & ~EVT & ~EVR & ~FU.EV, 'all'),
                         note='on_ref＝ln(開盤÷參考價)（本題用）；on_naive＝ln(開盤÷前一成交收盤)（錯的做法，除權息日會多出一個負的股利缺口）。這是全體事件日的資料驗證，不是依訊號分組')
out['valid_share_of_traded'] = float(FU.valid.sum() / max(has.sum(), 1))
out['lock_share_by_year'] = {int(y): float(FU.lock[P.IDX.year == y].sum() / max(has[P.IDX.year == y].sum(), 1)) for y in sorted(set(P.IDX.year))}

# ---- 各格名單結構（不含報酬）
cells = {}
for c in L.CELLS:
    for s in (0, 2):
        S = L.make_signal(P, UA, FU, RT, c, shift=s)
        df = pd.DataFrame([{k: x[k] for k in ('month', 'n_pool', 'n_tgt')} for x in S['info']])
        tr = df[df['month'] <= '2021-11']; va = df[df['month'] >= '2021-12']
        d = dict(n_rebal=int(len(df)))
        for nm, z in (('train', tr), ('valid', va)):
            d[nm] = dict(pool_median=float(z['n_pool'].median()), pool_min=int(z['n_pool'].min()), tgt_mean=float(z['n_tgt'].mean()), n_months=int(len(z)))
        if s == 0:
            ks = [x['k'] for x in S['info']]
            sets = [set(np.flatnonzero(S['sig'][k])) for k in ks]
            d['overlap_with_surge_names'] = int(sum(len(a & surge.get(k, set())) for a, k in zip(sets, ks)))
            d['total_names'] = int(df['n_tgt'].sum())
            d['top10_retained_next_month_mean'] = float(np.mean([len(a & b) for a, b in zip(sets[:-1], sets[1:])]))
            stay30 = []
            for (a, k2) in zip(sets[:-1], ks[1:]):
                o, _ = L.order_cell(P, UA, FU, k2, c)
                stay30.append(len(a & set(o[:L.NEXIT].tolist())))
            d['top10_still_in_top30_next_month_mean'] = float(np.mean(stay30))
            d['tpex_share_of_names'] = float(np.mean([np.mean([P.MK[k, j] == 2 for j in a]) for a, k in zip(sets, ks) if a]))
            Sk = L.make_signal(P, UA, FU, RT, c, shift=0, variant='keep')
            d['overlap_main_vs_keep_names'] = float(np.mean([len(a & set(np.flatnonzero(Sk['sig'][k]))) for a, k in zip(sets, ks)]))
            d['score_median_of_10th_name'] = float(np.median([x['scores'][-1] for x in S['info'] if x['scores']]))
        cells[f'{c}|+{s}'] = d
out['cells'] = cells
out['surge_total_names'] = int(sum(len(x) for x in surge.values()))
rows = L.signal_rows(P, RT, 0)
cs = []; labs = [f'{s}{w}' for s in L.SIGNALS for w in L.WINDOWS]
for i, (m, k) in enumerate(rows):
    if i % 3:
        continue
    F = {f'{s}{w}': FU.feats(k, w)[s] for s in L.SIGNALS for w in L.WINDOWS}
    ok = UA[k] & np.all([np.isfinite(x) for x in F.values()], axis=0)
    cs.append(pd.DataFrame({a: x[ok] for a, x in F.items()}).rank().corr().to_numpy())
cm = np.mean(cs, axis=0)
out['rank_corr_mean'] = {f'{a}-{b}': round(float(cm[i, j]), 3) for i, a in enumerate(labs) for j, b in enumerate(labs) if i < j}
# ON 與 ID 的橫斷面等級相關（20 日）
cc = []
for i, (m, k) in enumerate(rows):
    F = FU.feats(k, 20); ok = UA[k] & np.isfinite(F['ON'])
    cc.append(float(pd.Series(F['ON'][ok]).rank().corr(pd.Series(F['ID'][ok]).rank())))
out['rank_corr_ON20_ID20_mean'] = float(np.mean(cc))
(H / 'data_check.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:12000])
