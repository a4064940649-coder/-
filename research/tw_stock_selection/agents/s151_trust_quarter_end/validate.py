#!/usr/bin/env python3
"""S151 驗證期（凍結後只跑一次）：2021-12-30 收盤全現金重新起跑 → 2026-10-22 收盤；季底訊號 2021-12-30～2026-09-30 共 20 季；20 條路徑。
判定＝T0（取自 FROZEN.txt）＋V1～V4（S25 結構，對同骨架 REP）：
  V1 對 REP 年化成對差 > 0 的路徑 ≥ 15/20；V2 成對差中位數 ≥ +2 個百分點；
  V3 禁掉主跑「對 REP 貢獻最大的 5 筆剔除」（季＋代號；被禁者不剔除）後成對差中位數 > 0；
  V4 2022、2024-07～2025-04 兩段段內最大回撤成對差（凍結格 − REP）中位數都 ≥ −2 個百分點。
描述（不作判定）：同一套數字對 0050 含息；主候選與其餘格；隨機剔除對照；零成本／成本加倍；逐年；機制分組（驗證季）；
  SURGE（正式 E0，規則不動）持股在季初 10 日「是否在投信買超名單內」的報酬比較；B-VOL（benchlib v1.5 judge，全期連續主跑，暫定）。
results.json 已存在就拒絕重跑。python3 -I -B validate.py [--dry]（乾跑：剔除名單與機制分組換成亂數，輸出到 scratchpad）"""
import sys, json, hashlib, time, re
from pathlib import Path
import numpy as np, pandas as pd
H0 = Path(__file__).resolve().parent
sys.path.insert(0, str(H0))
import s151lib as L
from s151lib import s10lib, stlib

sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
DRY = '--dry' in sys.argv
H = H0
if not DRY:
    for n in ('PREREG', 'FROZEN'):
        assert sha(H / f'{n}.txt') == (H / f'{n}.sha256').read_text().split()[0], f'{n}.txt 與 sha256 不符'
    for n, v in re.findall(r'CODE_SHA256 (\S+) ([0-9a-f]{64})', (H / 'PREREG.txt').read_text()):
        assert sha(H / n) == v, f'{n} 在登記後被改過'
    assert not (H / 'results.json').exists(), 'results.json 已存在：驗證期只跑一次，拒絕重跑'
    FZT = (H / 'FROZEN.txt').read_text()
    FZID = re.search(r'FROZEN_CELL (\S+)', FZT).group(1); T0 = re.search(r'T0_PASS (\S+)', FZT).group(1) == 'True'
else:
    FZID, T0 = L.CELLS[-1], False
    H = L.SCR / 'dry'; H.mkdir(parents=True, exist_ok=True)
assert FZID in L.CELLS
t_all = time.time()
X = L.Ctx(); P = X.P
TA, TB, END = X.lastb(L.TRAIN_START), X.lastb(L.TRAIN_END_BEFORE), P.T - 1
QV = X.q_in(TB, P.T - 2); QTR = X.q_in(TA + 1, TB - 60); QALL = QTR + QV
med = lambda v: float(np.median(v))
E50 = pd.Series(P.E50, index=P.IDX)
CELLS = list(L.CELLS)
dryflag = lambda c: (lambda q: X.flags(q, c, rng=np.random.default_rng(q))) if DRY else None


def run(c, s, off, cost='strict', flagfn=None, block=None, a=TB, b=END, ql=QV):
    ff = flagfn if flagfn is not None else (None if c.startswith('REP') else dryflag(c))
    return L.simulate(X, L.build_events(X, c, s, off, a, b, ql, flagfn=ff, block=block), a, b, cost=cost)


ev = E50.iloc[TB:END + 1]
e50c, e50dd, e50seg = L.cagr(ev), L.maxdd(ev), L.seg_dd(ev)
res = dict(meta=dict(dry=DRY, frozen=FZID, T0=T0, primary=L.PRIMARY, start=str(P.IDX[TB].date()), end=str(P.IDX[END].date()), n_q=len(QV), q=[str(P.IDX[q].date()) for q in QV],
                     e50=dict(cagr=e50c, mdd=e50dd, seg=e50seg)), rep={}, cells={})
repnav = {}; rep = {p: [] for p in ('M300', 'T50')}
for s, off in L.PATHS:
    for p in rep:
        if s == 0:
            repnav[(p, off)] = run(f'REP|{p}', 0, off)
        nv, sx = repnav[(p, off)]
        rep[p].append(dict(cagr=L.cagr(nv), mdd=L.maxdd(nv), seg=L.seg_dd(nv), turnover=sx['turnover_per_year'], cost_y=sx['cost_per_year']))
sharpe = lambda nv: float(nv.pct_change().dropna().mean() / nv.pct_change().dropna().std() * np.sqrt(245))
for p in rep:
    rc = np.array([x['cagr'] for x in rep[p]]); n0 = repnav[(p, 0)][0]
    res['rep'][p] = dict(cagr_median=med(rc), mdd_median=med([x['mdd'] for x in rep[p]]), vs_0050_median_pp=med((rc - e50c) * 100), vs_0050_n_pos=int((rc > e50c).sum()),
                         seg_median={k: med([x['seg'][k] for x in rep[p]]) for k in L.SEGV}, turnover_per_year=med([x['turnover'] for x in rep[p]]),
                         cost_per_year=med([x['cost_y'] for x in rep[p]]), main_sharpe=sharpe(n0), main_cagr=L.cagr(n0), main_mdd=L.maxdd(n0),
                         te_vs_0050_pct=float((n0.pct_change() - ev.pct_change()).std() * np.sqrt(245) * 100))
res['meta']['e50']['sharpe'] = sharpe(ev)
navs0 = {}; info = {}
for c in CELLS:
    p = L.parse(c)[0]
    rows = []
    for s, off in L.PATHS:
        nv, sx = run(c, s, off)
        rows.append(dict(cagr=L.cagr(nv), mdd=L.maxdd(nv), seg=L.seg_dd(nv), turnover=sx['turnover_per_year'], cost_y=sx['cost_per_year'], n_exc=sx['n_exc']))
        if (s, off) == (0, 0):
            navs0[c] = nv
    info[c] = rows
    cg = np.array([x['cagr'] for x in rows]); rc = np.array([x['cagr'] for x in rep[p]]); d = (cg - rc) * 100; d50 = (cg - e50c) * 100
    seg = {k: [(x['seg'][k] - y['seg'][k]) * 100 for x, y in zip(rows, rep[p])] for k in L.SEGV}
    seg50 = {k: [(x['seg'][k] - e50seg[k]) * 100 for x in rows] for k in L.SEGV}
    n0 = navs0[c]; r0 = repnav[(p, 0)][0]
    y = pd.DataFrame({'c': n0, 'rep': r0, 'e50': ev}).resample('YE').last()
    y = pd.concat([pd.DataFrame({'c': [1.0], 'rep': [1.0], 'e50': [ev.iloc[0]]}, index=[n0.index[0]]), y]).pct_change().dropna()
    res['cells'][c] = dict(cagr_median=med(cg), mdd_median=med([x['mdd'] for x in rows]), vs_rep_median_pp=med(d), vs_rep_n_pos=int((d > 0).sum()), vs_rep_min_pp=float(d.min()),
                           vs_rep_max_pp=float(d.max()), vs_rep_paths=[float(v) for v in d], vs_rep_mdd_median_pp=med([(x['mdd'] - y_['mdd']) * 100 for x, y_ in zip(rows, rep[p])]),
                           vs_rep_seg_median_pp={k: med(v) for k, v in seg.items()}, vs_0050_median_pp=med(d50), vs_0050_n_pos=int((d50 > 0).sum()),
                           vs_0050_mdd_median_pp=med([(x['mdd'] - e50dd) * 100 for x in rows]), vs_0050_seg_median_pp={k: med(v) for k, v in seg50.items()},
                           turnover_per_year=med([x['turnover'] for x in rows]), cost_per_year=med([x['cost_y'] for x in rows]), n_exclusions_main=int(rows[0]['n_exc']),
                           main=dict(cagr=L.cagr(n0), mdd=L.maxdd(n0), sharpe=sharpe(n0)),
                           yearly_main={str(i.year): dict(cell=float(r['c']), rep=float(r['rep']), e50=float(r['e50'])) for i, r in y.iterrows()})
    print(c, json.dumps({k: v for k, v in res['cells'][c].items() if k not in ('vs_rep_paths', 'yearly_main')}, ensure_ascii=False), f'{time.time()-t_all:.0f}s', flush=True)


def v3_block(c):
    """主跑：每筆剔除對 REP 的貢獻＝骨架權重 ×（REP 同期報酬 − 該股 q＋1 開盤 → q＋1＋H 開盤報酬）。取最大 5 筆。"""
    p, W, Hh = L.parse(c)
    r0 = repnav[(p, 0)][0]
    ff = dryflag(c)
    rec = []
    for q in QV:
        js, w = X.pool(q, p); f = ff(q) if ff else X.flags(q, c)
        t1 = q + 1; t2 = min(q + 1 + Hh, END)
        rr = float(r0.iloc[t2 - TB] / r0.iloc[t1 - 1 - TB] - 1)
        for j in f:
            with np.errstate(invalid='ignore', divide='ignore'):
                rj = P.G[t2 - 1, j] / P.G[t1, j] * (P.C[t1, j] / P.O[t1, j]) * ((P.O[t2, j] / P.REF[t2, j]) if t2 == q + 1 + Hh else (1 + P.R[t2, j])) - 1
            wj = float(w[js == j].sum())
            rec.append(dict(q=int(q), date=str(P.IDX[q].date()), j=int(j), code=str(P.COLS[j]), w=wj, r=float(rj), r_rep=rr, contrib_pp=float(wj * (rr - rj) * 100) if np.isfinite(rj) else 0.0))
    df = pd.DataFrame(rec)
    top5 = df.sort_values('contrib_pp', ascending=False).head(5)
    blk = {(int(r.q), int(r.j)) for r in top5.itertuples()}
    rc = np.array([x['cagr'] for x in rep[p]])
    bd = [(L.cagr(run(c, s, off, block=blk)[0]) - rc[i]) * 100 for i, (s, off) in enumerate(L.PATHS)]
    return dict(top5=top5.drop(columns=['q', 'j']).to_dict('records'), blocked_median_pp=med(bd), blocked_paths=[float(v) for v in bd], n_exclusions=int(len(df)),
                sum_contrib_pp=float(df['contrib_pp'].sum()), mean_r_flag_pct=float(df['r'].mean() * 100), mean_r_rep_pct=float(df['r_rep'].mean() * 100),
                share_flag_below_rep=float((df['r'] < df['r_rep']).mean()))


def judge(c, t0):
    F = res['cells'][c]; v3 = v3_block(c)
    V = dict(V1=F['vs_rep_n_pos'] >= 15, V2=F['vs_rep_median_pp'] >= 2.0, V3=v3['blocked_median_pp'] > 0, V4=all(F['vs_rep_seg_median_pp'][k] >= -2.0 for k in L.SEGV))
    V = {k: bool(v) for k, v in V.items()}
    p = L.parse(c)[0]; rc = np.array([x['cagr'] for x in rep[p]])
    vs50 = dict(V1_n_pos=F['vs_0050_n_pos'], V2_median_pp=F['vs_0050_median_pp'], V3_blocked_median_pp=med([(b / 100 + rc[i] - e50c) * 100 for i, b in enumerate(v3['blocked_paths'])]),
                V4_seg_median_pp=F['vs_0050_seg_median_pp'])
    vs50['all_pass'] = bool(vs50['V1_n_pos'] >= 15 and vs50['V2_median_pp'] >= 2 and vs50['V3_blocked_median_pp'] > 0 and all(v >= -2 for v in vs50['V4_seg_median_pp'].values()))
    return dict(cell=c, T0=bool(t0), **V, overall='通過' if (t0 and all(V.values())) else '不通過', v3=v3, vs_0050_s25=vs50)


res['verdict'] = judge(FZID, T0)
if L.PRIMARY != FZID:
    t0p = (re.search(r'PRIMARY_T0 (\S+)', FZT).group(1) == 'True') if not DRY else False
    res['primary_desc'] = judge(L.PRIMARY, t0p)
print('判定', json.dumps({k: v for k, v in res['verdict'].items() if k != 'v3'}, ensure_ascii=False), flush=True)

# ---- 隨機剔除、零成本、成本加倍（主跑）
desc = {}
for c in dict.fromkeys([FZID, L.PRIMARY]):
    p = L.parse(c)[0]
    r_s = L.cagr(repnav[(p, 0)][0]); r_z = L.cagr(run(f'REP|{p}', 0, 0, cost='zero')[0]); r_2 = L.cagr(run(f'REP|{p}', 0, 0, cost='strict_x2')[0])
    f_s = (L.cagr(navs0[c]) - r_s) * 100; f_z = (L.cagr(run(c, 0, 0, cost='zero')[0]) - r_z) * 100; f_2 = (L.cagr(run(c, 0, 0, cost='strict_x2')[0]) - r_2) * 100
    rng = np.random.default_rng(1510); rs, rz = [], []
    for i in range(50):
        fx = {q: X.flags(q, c, rng=rng) for q in QV}
        rs.append((L.cagr(run(c, 0, 0, flagfn=lambda q, fx=fx: fx[q])[0]) - r_s) * 100)
        rz.append((L.cagr(run(c, 0, 0, cost='zero', flagfn=lambda q, fx=fx: fx[q])[0]) - r_z) * 100)
    rs, rz = np.array(rs), np.array(rz)
    desc[c] = dict(main_vs_rep_pp=dict(strict=f_s, zero=f_z, strict_x2=f_2),
                   random=dict(strict=dict(mean=float(rs.mean()), p05=float(np.quantile(rs, .05)), p95=float(np.quantile(rs, .95)), rank_pct=float((rs < f_s).mean())),
                               zero=dict(mean=float(rz.mean()), p05=float(np.quantile(rz, .05)), p95=float(np.quantile(rz, .95)), rank_pct=float((rz < f_z).mean()))))
res['desc'] = desc
res['mech_valid'] = L.mech(X, QV, rng=np.random.default_rng(2) if DRY else None)

# ---- SURGE（正式 E0，規則不動）：季底時的持股，季初 10 日報酬依「是否在全流動性池投信 20 日買超前 1/10 名單」分組
S0 = s10lib.make_signal_s10(P, X.UT, X.RT, shift=0)
navE, lg, _ = L.B.sim(P, S0, X.UT)
lastd = lambda d: P.IDX[P.IDX < pd.Timestamp(d)][-1]
e0 = dict(since2019=stlib.cagr(navE, lastd('2019-01-01'), P.IDX[-1]), n_closed=int((lg['why'] != 'open_end').sum()), n_all=int(len(lg)))
assert abs(e0['since2019'] - L.TARGET['since2019']) < 1e-12 and e0['n_closed'] == L.TARGET['n_closed'] and e0['n_all'] == L.TARGET['n_all'], 'E0 驗收失敗'
res['E0'] = e0
sg = {}
rngS = np.random.default_rng(3)
for per, ql in (('train', QTR), ('valid', QV)):
    rec = []
    for q in ql:
        if q + 10 > END:
            continue
        held = lg[(lg['ent_t'] <= q) & (lg['exit_t'] > q)]['j'].astype(int).unique()
        if not len(held):
            continue
        js = np.flatnonzero(X.UA[q]); x = X.trustw(q, 20)[js]; ok = np.isfinite(x) & (x > 0)
        n = min(max(int(round(len(js) * 0.1)), 1), int(ok.sum()))
        fl = set(js[ok][np.argsort(-x[ok], kind='stable')[:n]].tolist()) if not DRY else set(rngS.choice(js, size=n, replace=False).tolist())
        with np.errstate(invalid='ignore', divide='ignore'):
            r = P.G[q + 10, held] / P.G[q + 1, held] * (P.C[q + 1, held] / P.O[q + 1, held]) - 1
            pool_r = np.nanmean(P.G[q + 10, js] / P.G[q + 1, js] * (P.C[q + 1, js] / P.O[q + 1, js]) - 1)
        for j, rj in zip(held, r):
            rec.append(dict(q=str(P.IDX[q].date()), code=str(P.COLS[j]), flag=bool(j in fl), r=float(rj), ex=float(rj - pool_r)))
    df = pd.DataFrame(rec)
    a, b = df[df.flag], df[~df.flag]
    byq = df.groupby(['q', 'flag'])['ex'].mean().unstack()
    dq = (byq[True] - byq[False]).dropna() if (True in byq and False in byq) else pd.Series(dtype=float)
    sg[per] = dict(n_holdings=int(len(df)), n_flag=int(len(a)), n_unflag=int(len(b)), flag_mean_ex_pct=float(a['ex'].mean() * 100) if len(a) else None,
                   unflag_mean_ex_pct=float(b['ex'].mean() * 100) if len(b) else None, flag_mean_r_pct=float(a['r'].mean() * 100) if len(a) else None,
                   unflag_mean_r_pct=float(b['r'].mean() * 100) if len(b) else None, n_q_both=int(len(dq)), diff_by_q_mean_pct=float(dq.mean() * 100) if len(dq) else None,
                   diff_by_q_t=float(dq.mean() / (dq.std(ddof=1) / np.sqrt(len(dq)))) if len(dq) > 2 else None, flag_win_share=float((a['ex'] > 0).mean()) if len(a) else None)
res['surge_holdings_h10'] = dict(note='SURGE 規則不動；季底收盤時持有中的股票（不管之後何時出場），看該股 q＋1 開盤 → q＋10 收盤的報酬；ex＝減同期全流動性池等權平均；只作描述', **sg)
print('SURGE', json.dumps(sg, ensure_ascii=False), flush=True)

# ---- B-VOL（benchlib v1.5 judge；暫定）：全期連續主跑（2016-01-30 起，s=0、off=0），凍結格與其 REP
sys.path.insert(0, str(L.AG.parent / 'benchmark'))
import benchlib as BL                                          # noqa: E402
pz = L.parse(FZID)[0]
cont = {FZID: run(FZID, 0, 0, a=TA, b=END, ql=QALL)[0], f'REP|{pz}': run(f'REP|{pz}', 0, 0, a=TA, b=END, ql=QALL)[0]}
res['bvol'] = {}
for c, nav in cont.items():
    lab_ = 'FROZEN' if c == FZID else 'REP'
    sr = nav.pct_change().dropna()
    try:
        j = BL.judge(sr, P.IDX[TA], P.IDX[TB], P.IDX[TB + 1], P.IDX[END], strategy_start=sr.index[0], strategy_sha256=BL.series_sha256(sr), p_adj=None)
        jj = json.loads(BL.judge_json(j))
        (H / f'bvol_judge_{lab_}.json').write_text(json.dumps(jj, ensure_ascii=False, indent=1))
        vs = {}
        for lab, e in jj['variants'].items():
            vs[lab] = {k: e.get(k) for k in ('branch', 'beat', 'failed', 'sigma_star', 'p_raw', 'vol_ratio_bvol', 'vol_ratio_b0050')}
            for b in ('BVOL', 'B0050'):
                d = e.get('detail', {}).get(b)
                if d:
                    pk = lambda z: {k: z.get(k) for k in ('cagr', 'vol', 'sharpe', 'mdd_daily')}
                    vs[lab][b] = dict(strategy=pk(d['strategy']), benchmark=pk(d['benchmark']), excess_ann_mean=d.get('excess_ann_mean'), excess_t_hac=d.get('excess_t_hac'), d_sharpe=d.get('d_sharpe'))
        res['bvol'][lab_] = dict(cell=c, verdict=jj['verdict'], beat_provisional=jj['beat_provisional'], final=jj['final'], variants=vs)
    except Exception as e:
        res['bvol'][lab_] = dict(cell=c, error=f'{type(e).__name__}: {e}')
print('B-VOL', json.dumps(res['bvol'], ensure_ascii=False, default=str)[:2500], flush=True)
res['meta']['runtime_s'] = round(time.time() - t_all, 1)
(H / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
pd.DataFrame({**{f'{c}|main': navs0[c] for c in CELLS}, **{f'REP|{p}|main': repnav[(p, 0)][0] for p in rep}, '0050': ev / ev.iloc[0],
              **{f'{c}|cont': cont[c] for c in cont}}).to_csv(H / 'main_navs.csv.gz')
print(json.dumps(dict(rep=res['rep'], desc=desc), ensure_ascii=False, default=str))
print(res['meta'])
