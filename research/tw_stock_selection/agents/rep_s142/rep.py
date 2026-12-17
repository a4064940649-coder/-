#!/usr/bin/env python3
"""REP-S142：獨立複製 S142 凍結買進格 DN_H10（不讀原研究程式；規格見 SPEC_READ.txt）。
只 import 正式引擎公開函式（同 agents/official_nav/run_official.py 的載入方式、五個開關全開）。
用法：python3 -I -B rep.py   輸出 out/rep_results.json、out/events_dn.csv、out/trades_main_*.csv
暫存（面板快取）放 scratchpad/rep_s142（用完刪）。"""
import sys, json, time, resource, gc, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/rep_s142/cache')
TMP.mkdir(parents=True, exist_ok=True)
OUT = HERE / 'out'; OUT.mkdir(exist_ok=True)
NOT = ROOT / 'raw' / 'tsd_extra' / 'marginratio_notices_twse'
VARIANT = sys.argv[1] if len(sys.argv) > 1 else 'v1'
t00 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)

sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib                                              # noqa: E402
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib, COSTS   # noqa: E402
for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                  (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
    setattr(mod, attr, TMP)
cslib.EXRIGHT_FIX = True; cslib.DEADLINE_FIX = True; cslib.INS15_MASK = True
cslib.REDUCE_FIX = True; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV

P = s19lib.load()
s19lib.e50_fix_suspension(P)
INNOV, _ = s4lib.innov_panel(P)
UT = stlib.universe(P, 'twse') & ~INNOV
S, _ = s19lib.rev_std(P)
avA = s19lib.a10_rows(P, list(S.index))                     # 正式 A10 換股日（底倉帶狀拉回日）
A10 = sorted(set(int(v) for v in avA.values() if 61 <= v < P.T))
for a in ('H', 'L', 'VOL', 'CHG', 'HF', 'VOLF', 'adjH', 'HI240', 'MA60', 'nbar', 'F_HI', 'IDXC', 'listed', 'NEARHI', 'V60', 'has', 'F_MA20'):
    if hasattr(P, a):
        delattr(P, a)
del INNOV, S; gc.collect()
IDX = pd.DatetimeIndex(P.IDX); T = P.T
col = {c: i for i, c in enumerate(P.COLS)}
print('載入', IDX[P.t0].date(), IDX[-1].date(), T, P.N, f'{time.time()-t00:.0f}s', rss(), 'MB', flush=True)

# ------------------------------------------------------------- 事件
d = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(str(NOT / '*' / '*.parquet')))], ignore_index=True)
d['date'] = pd.to_datetime(d['date']); d['code'] = d['code'].astype(str).str.strip()
d['af'] = pd.to_datetime(d['adjust_from'].astype('string').str.strip().replace('', pd.NA), errors='coerce')
days = np.array(sorted(d['date'].unique()))
row_of = {pd.Timestamp(x): i for i, x in enumerate(IDX)}
miss = [str(pd.Timestamp(x).date()) for x in days if pd.Timestamp(x) not in row_of]
on = d.groupby('date')['code'].apply(set).to_dict()
newadj = d[d['af'] > d['date']].groupby('date')['code'].apply(set).to_dict()
ev = []
for i in range(1, len(days)):
    dd, dp = pd.Timestamp(days[i]), pd.Timestamp(days[i - 1])
    new = on[dd] - on.get(dp, set())
    for c in sorted(new & newadj.get(dd, set())):
        ev.append((dd, c))
n_ent_raw = len(ev)
R = np.nan_to_num(P.R, nan=0.0)
rows = []
for dd, c in ev:
    if dd not in row_of:
        continue
    td = row_of[dd]; a = td + 1
    if c not in col or a >= T:
        continue
    j = col[c]
    r5 = float(np.prod(1 + R[td + 1:a + 5, j]) - 1) if a + 4 < T else np.nan
    rows.append(dict(d=td, a=a, j=j, code=c, date=str(dd.date()), r5=r5, ut_d=bool(UT[td, j]), ut_sig=bool(UT[a + 4, j]) if a + 4 < T else False))
E = pd.DataFrame(rows)
TOL = {'v1': 0.0}.get(VARIANT, 1e-9)                      # v1＝第一版（浮點誤差會漏掉恰好 −10% 的事件）；v2 起加 1e-9 容差（規格「≤ −10%」含等號）
DN = E[E['r5'] <= -0.10 + TOL].copy()
DN.to_csv(OUT / f'events_dn_{VARIANT}.csv', index=False)
D_TR0, D_TR1 = pd.Timestamp('2016-01-29'), pd.Timestamp('2021-12-30')
D_VE = pd.Timestamp('2026-10-22')
t_tr1 = row_of[D_TR1]
ev_stats = dict(n_ent_raw=n_ent_raw, n_ent_tradable=int(len(E)), notice_days=len(days), notice_days_missing_in_panel=miss[:10],
                ent_pool_d=int(E['ut_d'].sum()),
                ent_pool_d_train=int((E['ut_d'] & (E['a'].map(lambda x: IDX[x]) >= D_TR0) & (E['a'].map(lambda x: IDX[x]) <= D_TR1)).sum()),
                ent_pool_d_valid=int((E['ut_d'] & (E['a'].map(lambda x: IDX[x]) > D_TR1)).sum()),
                dn_all=int(len(DN)), dn_pool_d=int(DN['ut_d'].sum()),
                dn_pool_sig_train=int((DN['ut_sig'] & (DN['a'] + 4 >= row_of[D_TR0] - 0) & (DN['a'] + 4 < t_tr1)).sum()),
                dn_pool_sig_valid=int((DN['ut_sig'] & (DN['a'] + 4 >= t_tr1)).sum()))
print('事件', ev_stats, flush=True)


def make_sig(shift, min_sig_row=0):
    sig = np.zeros((T, P.N), bool); rank = np.full((T, P.N), np.nan)
    for r in DN.itertuples():
        k = r.a + 4 + shift                                  # 訊號列（買進列 − 1）
        if k + 1 >= T or k < min_sig_row:
            continue
        if not UT[k, r.j]:
            continue
        sig[k, r.j] = True
        v = -r.r5
        rank[k, r.j] = v if not np.isfinite(rank[k, r.j]) else max(rank[k, r.j], v)
    info = [dict(k=int(k), n_tgt=10, month=str(IDX[k].date())) for k in A10]
    return dict(sig=sig, rank=rank, X=np.zeros((T, P.N), bool), SD=None, max_hold=10, info=info,
                sigrows=np.zeros(T, bool), RQ={})


EMPTY = dict(sig=np.zeros((T, P.N), bool), rank=np.full((T, P.N), np.nan), X=np.zeros((T, P.N), bool), SD=None, max_hold=None,
             info=[dict(k=int(k), n_tgt=10, month=str(IDX[k].date())) for k in A10], sigrows=np.zeros(T, bool), RQ={})


def sim(Sg, cap, block=None):
    return s10lib.simulate_s10(P, Sg, UT, sat_w=0.7, sizing='W10', lock=False, cost=COSTS['strict'], capital=cap, block=block)


def sim_restart(Sg, cap, block=None):
    """重新起跑：資金縮放使 2021-12-30 淨值＝名目資金（迭代 3 次）。"""
    c = cap
    for _ in range(4):
        nav, lg, st = sim(Sg, c, block)
        v = float(nav.loc[D_TR1])
        if abs(v / cap - 1) < 1e-9:
            break
        c = c * cap / v
    return nav, lg, st, c


CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
SEG = {'2022': ('2022-01-01', '2022-12-31'), '2024-07~2025-04': ('2024-07-01', '2025-04-30')}
res = dict(variant=VARIANT, events=ev_stats, train={}, valid={}, valid_block={}, seg_dd={})
# ------------------------------------------------------------- 訓練
cur_tr = {}
for cap in CAPS:
    nav, _, _ = sim(EMPTY, cap)
    cur_tr[cap] = nav
main = {}
for s in range(4):
    Sg = make_sig(s)
    for cap in CAPS:
        nav, lg, st = sim(Sg, cap)
        key = f'{int(cap/1e4)}萬|+{s}'
        x = stlib.cagr(nav, D_TR0, D_TR1); b = stlib.cagr(cur_tr[cap], D_TR0, D_TR1)
        res['train'][key] = dict(cell=x, cur=b, diff=x - b)
        if s == 0 and cap == 1e6:
            lgw = lg[(lg['ent_date'] >= D_TR0) & (lg['ent_date'] <= D_TR1)]
            main['train'] = dict(cagr=x, cur=b, maxdd=stlib.maxdd(nav, D_TR0, D_TR1), cur_maxdd=stlib.maxdd(cur_tr[cap], D_TR0, D_TR1),
                                 n_trades_window=int(len(lgw)), n_closed_window=int((lgw['why'] != 'open_end').sum()),
                                 win_rate=float((lgw['ret'] > 0).mean()) if len(lgw) else None, avg_ret=float(lgw['ret'].mean()) if len(lgw) else None,
                                 n_buy_signals=int(Sg['sig'][:t_tr1].sum()), blk_limup=st['blk_limup'], noslot=st['noslot'], blk_min=st['blk_min'],
                                 avg_npos=st['avg_npos'])
            lg.drop(columns=['j']).to_csv(OUT / f'trades_main_full_{VARIANT}.csv', index=False)
        del nav, lg, st
    del Sg; gc.collect()
    print('訓練位移', s, f'{time.time()-t00:.0f}s', rss(), 'MB', flush=True)
dtr = np.array([v['diff'] for v in res['train'].values()])
res['train_summary'] = dict(median_diff=float(np.median(dtr)), n_ge_025=int((dtr >= 0.0025).sum()), n_pos=int((dtr > 0).sum()),
                            cell_median=float(np.median([v['cell'] for v in res['train'].values()])),
                            cur_median=float(np.median([v['cur'] for v in res['train'].values()])),
                            T0=bool(np.median(dtr) >= 0.01 and (dtr >= 0.0025).sum() >= 14))
res['main_train'] = main['train']
print('訓練', res['train_summary'], main['train'], flush=True)
del cur_tr; gc.collect()

# ------------------------------------------------------------- 驗證（重新起跑）
cur_v = {}
for cap in CAPS:
    nav, _, _, c = sim_restart(EMPTY, cap)
    cur_v[cap] = nav
blk = None
navs_v = {}
for s in range(4):
    Sg = make_sig(s, min_sig_row=t_tr1)
    for cap in CAPS:
        nav, lg, st, c = sim_restart(Sg, cap)
        key = f'{int(cap/1e4)}萬|+{s}'
        x = stlib.cagr(nav, D_TR1, D_VE); b = stlib.cagr(cur_v[cap], D_TR1, D_VE)
        res['valid'][key] = dict(cell=x, cur=b, diff=x - b, cap_scaled=c)
        sd = {}
        for nm, (a0, a1) in SEG.items():
            sd[nm] = dict(cell=stlib.maxdd(nav, a0, a1), cur=stlib.maxdd(cur_v[cap], a0, a1))
            sd[nm]['diff'] = sd[nm]['cell'] - sd[nm]['cur']
        res['seg_dd'][key] = sd
        if s == 0 and cap == 1e6:
            blk, top = s2lib.block_from(lg, 5)
            main['valid'] = dict(cagr=x, cur=b, maxdd=stlib.maxdd(nav, D_TR1, D_VE), cur_maxdd=stlib.maxdd(cur_v[cap], D_TR1, D_VE),
                                 n_trades=int(len(lg)), n_closed=int((lg['why'] != 'open_end').sum()),
                                 win_rate=float((lg['ret'] > 0).mean()), avg_ret=float(lg['ret'].mean()),
                                 top5=[dict(code=str(r.code), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), ret=float(r.ret), pnl=float(r.pnl)) for r in top.itertuples()],
                                 n_buy_signals=int(Sg['sig'].sum()), blk_limup=st['blk_limup'], noslot=st['noslot'], avg_npos=st['avg_npos'])
            lg.drop(columns=['j']).to_csv(OUT / f'trades_main_valid_{VARIANT}.csv', index=False)
        del nav, lg, st
    del Sg; gc.collect()
    print('驗證位移', s, f'{time.time()-t00:.0f}s', rss(), 'MB', flush=True)
for s in range(4):
    Sg = make_sig(s, min_sig_row=t_tr1)
    for cap in CAPS:
        nav, lg, st, c = sim_restart(Sg, cap, block=blk)
        key = f'{int(cap/1e4)}萬|+{s}'
        x = stlib.cagr(nav, D_TR1, D_VE); b = stlib.cagr(cur_v[cap], D_TR1, D_VE)
        res['valid_block'][key] = dict(cell=x, cur=b, diff=x - b)
        del nav, lg, st
    del Sg; gc.collect()
dv = np.array([v['diff'] for v in res['valid'].values()])
db = np.array([v['diff'] for v in res['valid_block'].values()])
s1 = np.array([v['2022']['diff'] for v in res['seg_dd'].values()])
s2 = np.array([v['2024-07~2025-04']['diff'] for v in res['seg_dd'].values()])
V = dict(V1=bool((dv > 0).sum() >= 15), V2=bool(np.median(dv) >= 0.02), V3=bool(np.median(db) > 0),
         V4=bool(np.median(s1) >= -0.02 and np.median(s2) >= -0.02))
res['valid_summary'] = dict(median_diff=float(np.median(dv)), n_pos=int((dv > 0).sum()), n_ge_025=int((dv >= 0.0025).sum()),
                            cell_median=float(np.median([v['cell'] for v in res['valid'].values()])),
                            cur_median=float(np.median([v['cur'] for v in res['valid'].values()])),
                            block_median_diff=float(np.median(db)), block_n_pos=int((db > 0).sum()),
                            seg2022_dd_diff_median=float(np.median(s1)), seg2024_dd_diff_median=float(np.median(s2)), **V,
                            verdict='通過' if (res['train_summary']['T0'] and all(V.values())) else '不通過')
res['main_valid'] = main['valid']
res['runtime_s'] = round(time.time() - t00); res['peak_rss_mb'] = rss()
(OUT / f'rep_results_{VARIANT}.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float))
print('驗證', res['valid_summary'], main['valid'], flush=True)
print('done', f'{time.time()-t00:.0f}s', rss(), 'MB')
