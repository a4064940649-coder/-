#!/usr/bin/env python3
"""LONG-S104 正式跑（只跑一次；results.json 存在就拒跑）。DRY=1 只做結構檢查（不跑任何放空／雙向套筒、不印報酬）。
用法：python3 -I -B run_long_s104.py            （正式）
      DRY=1 python3 -I -B run_long_s104.py      （乾跑，輸出到 scratchpad/long_s104/dry.json）"""
import os, sys, json, time, resource, hashlib, gc
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
DRYV = os.environ.get('DRY', '')
DRY = DRYV == '1'          # 乾跑 1：只到 A4／名單／可融券（不跑套筒）
DRY2 = DRYV == '2'         # 乾跑 2：套筒換成假引擎（淨值為固定正弦、報酬 0 的假交易），只檢查程式路徑能跑完；不跑任何真套筒、輸出只寫 scratchpad
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s104')
SCR.mkdir(parents=True, exist_ok=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
t00 = time.time(); rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    LOG.append(f'[{time.time() - t00:7.1f}s {rss():5d}MB] {s}')
    print(LOG[-1], flush=True)


# ---------------------------------------------------------------- 啟動核對
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG 與登記 sha 不符'
OUT = SCR / 'dry2' if DRY2 else HERE
OUT.mkdir(parents=True, exist_ok=True)
if not (DRY or DRY2):
    for ln in (HERE / 'CODE.sha256').read_text().splitlines():
        h, f = ln.split()
        assert sha(HERE / f) == h, f'{f} 與 CODE.sha256 不符'
    assert not (HERE / 'results.json').exists(), 'results.json 已存在（正式跑只一次）'

import s104long as S                                            # noqa: E402
T, LB, L, C = S.T, S.LB, S.L, S.C
FZ = json.loads((S.ORIG / 'FROZEN.json').read_text())
assert S.sha(S.ORIG / 'FROZEN.json') == '7d8a28308dd49d3a7f4ad51170868e1e91172563a413f57f1353d2dca9823ea9'
assert S.sha(S.ORIG / 's104lib.py') == '77ec48c84bb87d7a3655d1cef7e36bc91dc997e66442947e612bb8ff2d5c34b2'
assert S.sha(S.ORIG / 's104cells.py') == '5b27490fe57a97a01090f00441e263fa33487acc1be418d0551c2f044c8a52c9'
K1C = FZ['selection']['K1']['frozen']; K2C = FZ['selection']['K2']['frozen']
assert K1C == 'K1|rebal|all|none' and K2C == 'K2|v20M|slope5|short_small'
assert C.K1_CELLS[K1C] == FZ['frozen_params']['K1'] and C.K2_CELLS[K2C] == FZ['frozen_params']['K2']
res = dict(meta=dict(prereg_sha=sha(HERE / 'PREREG.txt'), code_sha={f: sha(HERE / f) for f in ('s104long.py', 'run_long_s104.py')}, dry=DRY,
                     engine_sha=T.SRC_SHA, frozen=dict(K1=K1C, K2=K2C), n_trials=S.N_TRIALS))

P, U = T.panel()
d = S.make_d(P, U, 'v3')
IDXB = P.IDX[d.TA:d.TE + 1]
log('panel', P.T, P.N, 'TA', IDXB[0].date(), 'TE', IDXB[-1].date())

# ---------------------------------------------------------------- A0 多頭部分＝基底
acc = {}
BASE = {}
for ver, cost, key in (('v3', 'strict', 'v3'), ('v3', 'x2', 'v3x2'), ('v2', 'strict', 'v2')):
    r = T.run(version=ver, cost=cost)
    b = LB.base_nav(ver, cost)
    mine = r.nav.reindex(b.index)
    acc[f'A0_{key}'] = dict(same_index=bool(mine.index.equals(b.index) and len(b) == 4618 and b.index.equals(IDXB)),
                            max_abs_diff_cent=float((mine.round(2) - b.round(2)).abs().max()), end=float(b.iloc[-1]))
    BASE[key] = b
    del r; gc.collect()
T._set_version('v3')
acc['A0_ok'] = all(acc[f'A0_{k}']['same_index'] and acc[f'A0_{k}']['max_abs_diff_cent'] == 0 for k in ('v3', 'v3x2', 'v2')) and round(acc['A0_v3']['end'], 2) == 52939143.42
log('A0', json.dumps(acc))
E50 = pd.Series(P.E50[d.TA:d.TE + 1], index=IDXB); E50 = E50 / E50.iloc[0] * 1e6

# ---------------------------------------------------------------- 訊號
RT = T.surge_rt('B2')
d.SG, d.KK, MONTHS = S.signals(P, U, RT)
# A3：位移 0 名單獨立重建
rows0 = {}
for mi in range(d.KK.shape[1]):
    k = int(d.KK[0, mi])
    if k < 0 or k <= d.TA or k >= d.TE:
        continue
    s = d.SG[0, mi].astype(float)
    ok = np.flatnonzero(U[k] & np.isfinite(s) & ~P.F_MA60[k])
    rows0[k] = list(ok[np.argsort(s[ok], kind='stable')][:10])
ncand = {k: int((U[k] & np.isfinite(d.SG[0, mi].astype(float)) & ~P.F_MA60[k]).sum()) for mi, k in enumerate(d.KK[0]) if k in rows0}
log('signals months', len(MONTHS), 'shift0 rows', len(rows0), 'first', P.IDX[min(rows0)].date(), 'last', P.IDX[max(rows0)].date(),
    'cand median', int(np.median(list(ncand.values()))), 'min', min(ncand.values()))

# ---------------------------------------------------------------- K2 市值（A4）
SH, shinfo = S.shares_panel(P)
MC = S.mcap(P, SH); del SH; gc.collect()
cov = (np.isfinite(MC) & U).sum(1) / np.maximum(U.sum(1), 1)
yrs = P.IDX.year
cov_y = {int(y): float(cov[(yrs == y) & (np.arange(P.T) >= d.TA)].mean()) for y in range(2008, 2027)}
acc['A4'] = dict(shares_info=shinfo, mcap_cov_in_U_by_year=cov_y, min_year=float(min(cov_y.values())))
acc['A4_ok'] = acc['A4']['min_year'] >= 0.90 and shinfo['cut_date'] == '2013-01-02'
log('A4 mcap coverage by year', json.dumps({k: round(v, 4) for k, v in cov_y.items()}))
d.MC = MC; d.AMT20 = S.amt20(P)

# ---------------------------------------------------------------- 可融券、平盤
ELIG, PROXY, REAL, minfo = S.margin_elig(P)
BAN = S.uptick_days(P)
t_m = minfo['t_from']
log('margin', json.dumps(minfo), 'ban days in 2008+', int(BAN[d.TA:].sum()))
res['margin_info'] = minfo

if DRY:
    k0rows = sorted(rows0)
    picks = [(k, j) for k in k0rows if k >= t_m for j in rows0[k]]
    out = dict(acc=acc, n_months=len(MONTHS), n_rows_shift0=len(rows0), cand_median=float(np.median(list(ncand.values()))),
               picks_after2015=len(picks), proxy_yes_real_no=int(sum(PROXY[k, j] and not REAL[k, j] for k, j in picks)),
               real_no=int(sum(not REAL[k, j] for k, j in picks)), ban_days=int(BAN[d.TA:].sum()))
    (SCR / 'dry.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    log('DRY done', json.dumps(out, ensure_ascii=False)[:1500])
    sys.exit(0)

# ---------------------------------------------------------------- 正式：A3／A0 不過就停
assert acc['A0_ok'] and acc['A4_ok'], f'驗收不過：{acc}'
if DRY2:
    def _stub(d_, side, cand, exitf, t_start, t_end, slots=10, **kw):
        nav = np.full(d_.T, np.nan); tt = np.arange(t_start, t_end + 1)
        nav[t_start:t_end + 1] = 1.0 + 0.01 * np.sin(tt / 50.0)
        lg = []
        for t in range(t_start, t_end):
            c = cand(t)
            if c is not None and len(c):
                for j in list(c)[:slots]:
                    lg.append((int(j), t + 1, min(t + 21, t_end), 0.0, 'rebal'))
        return nav, pd.DataFrame(lg, columns=['j', 'ent_t', 'exit_t', 'ret', 'why'])
    L.sleeve = _stub

# k1_run 的 rows 不對外，用 hold_to 反推：包一層 sleeve 攔截
_orig_sleeve = L.sleeve
CAP = {}


def _spy(d_, side, cand, exitf, t_start, t_end, **kw):
    CAP['hold_to'] = kw.get('hold_to'); CAP['cand'] = cand
    return _orig_sleeve(d_, side, cand, exitf, t_start, t_end, **kw)


L.sleeve = _spy
navS0, trS0, info0 = C.k1_run(d, K1C, 0)
L.sleeve = _orig_sleeve
rowsK = {k: [int(j) for j in CAP['cand'](k)] for k in CAP['hold_to']}
acc['A3'] = dict(n_rows=len(rowsK), same=bool(rowsK.keys() == rows0.keys() and all(rowsK[k] == [int(j) for j in rows0[k]] for k in rows0)))
acc['A3_ok'] = acc['A3']['same']
# A2 會計自檢
nZ, tZ, _ = C.k1_run(d, K1C, 0, borrow=0.0, cost='zero')
nZL, tZL, _ = C.k1_run(d, K1C, 0, borrow=0.0, cost='zero', side=+1)
mm = tZ.merge(tZL, on=['j', 'ent_t', 'exit_t'], suffixes=('_s', '_l'))
acc['A2'] = dict(n_short=int(len(tZ)), n_long=int(len(tZL)), n_matched=int(len(mm)), max_abs_ret_sum=float((mm['ret_s'] + mm['ret_l']).abs().max()))
acc['A2_ok'] = acc['A2']['max_abs_ret_sum'] < 1e-9 and acc['A2']['n_matched'] >= 0.9 * acc['A2']['n_short']
# A1 組合不動到多方
b3 = BASE['v3']
z = S.ser(navS0, d)
acc['A1'] = dict(k1_w0=float((S.overlay(b3, z, 0.0) / b3 - 1).abs().max()), k2_w0=float((S.blend(b3, z, 0.0) / b3 - 1).abs().max()))
acc['A1_ok'] = max(acc['A1'].values()) < 1e-12
log('A1 A2 A3', json.dumps({k: acc[k] for k in ('A1', 'A2', 'A3')}))
del nZ, tZ, nZL, tZL, mm
if not (acc['A1_ok'] and acc['A2_ok'] and acc['A3_ok']) and not DRY2:
    res['acceptance'] = acc
    (SCR / 'stopped_acc.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    log('驗收不過，停止'); (HERE / 'run_log.txt').write_text('\n'.join(LOG) + '\n'); sys.exit(3)
res['acceptance'] = acc

# ---------------------------------------------------------------- K1 評估
WK = list(S.WIN)
BEARS = list(LB.BEARS)


def eval_k1(navS, base):
    s = S.ser(navS, d) if not isinstance(navS, pd.Series) else navS
    o = dict(short={k: S.brief_win(s, k) for k in WK})
    bb = {k: S.brief_win(base, k) for k in WK}
    for w in (0.3, 0.5):
        cb = S.overlay(base, s, w)
        x = {}
        for k in WK:
            c = S.brief_win(cb, k)
            x[k] = dict(CAGR=c['CAGR'], maxDD=c['maxDD'], sharpe=c['sharpe'], d_CAGR=c['CAGR'] - bb[k]['CAGR'], d_maxDD=c['maxDD'] - bb[k]['maxDD'],
                        d_sharpe=c['sharpe'] - bb[k]['sharpe'])
        bc = LB.bears(cb); bs = LB.bears(base)
        x['bears_d_mdd'] = {k: bc[k]['mdd'] - bs[k]['mdd'] for k in BEARS}
        x['bears_mdd'] = {k: bc[k]['mdd'] for k in BEARS}
        o[f'combo_w{w}'] = x
    bsl = LB.bears(s)
    o['short_bears'] = {k: dict(seg_ret=bsl[k]['seg_ret'], mdd=bsl[k]['mdd']) for k in BEARS}
    o['corr_base'] = {k: S.corr(s, base, k) for k in ('TR', 'VA', 'FULL')}
    return o


def summarize(P20):
    """P20：list of eval dict → 每個葉子的 median/min/max/n_pos。"""
    def rec(xs):
        if isinstance(xs[0], dict):
            return {k: rec([x[k] for x in xs]) for k in xs[0]}
        return S.med_summary(xs)
    return rec(P20)


def run_k1_variant(dv, base, borrow=0.02, cost='strict', keep=False):
    P20, navs, trs = [], {}, {}
    for si in S.SHIFTS:
        nav, tr, info = C.k1_run(dv, K1C, si, borrow=borrow, cost=cost)
        assert np.all(np.isfinite(nav[dv.TA:dv.TE + 1])) and np.nanmin(nav[dv.TA:dv.TE + 1]) > 0, '套筒淨值非正'
        P20.append(eval_k1(nav, base))
        if keep or si == 0:
            navs[si] = S.ser(nav, dv); trs[si] = tr
    return P20, navs, trs


K1 = {}
NAVM = dict(base_v3=b3, e0050=E50)
# 主口徑
P20m, navm, trm = run_k1_variant(d, b3, keep=True)
K1['main'] = summarize(P20m)
log('K1 main done')
NAVM['K1_short_main'] = navm[0]
NAVM['K1_combo_w0.3'] = S.overlay(b3, navm[0], 0.3); NAVM['K1_combo_w0.5'] = S.overlay(b3, navm[0], 0.5)
pd.DataFrame({f's{si}': navm[si] for si in S.SHIFTS}).round(6).to_csv(OUT / 'nav_k1_paths.csv.gz')


def cnt(P20, *keys):
    v = []
    for p in P20:
        x = p
        for k in keys:
            x = x[k]
        v.append(x)
    return np.array(v, float)


# 借券費敏感度
P20b = {}
for bw in (0.0, 0.01, 0.03, 0.05):
    P20b[bw], nv, _ = run_k1_variant(d, b3, borrow=bw)
    K1[f'borrow{int(bw * 100)}'] = summarize(P20b[bw])
    NAVM[f'K1_short_borrow{int(bw * 100)}'] = nv[0]
    log('K1 borrow', bw, 'done')
# 成本 ×2
with S.CostX2():
    P20x, nv, _ = run_k1_variant(d, BASE['v3x2'])
K1['cost_x2'] = summarize(P20x); NAVM['K1_short_x2'] = nv[0]
assert L.FEE == 0.001425 * 0.28 and L.TAX == 0.003 and L.XSLIP == 0.003 and L.SBL_FEE == 0.0008
log('K1 x2 done')
# 零成本零借券費（毛）
P20z, nv, _ = run_k1_variant(d, b3, borrow=0.0, cost='zero')
K1['gross_zero'] = summarize(P20z); NAVM['K1_short_gross'] = nv[0]
log('K1 gross done')
# E 可融券
dE = S.make_d(P, U & ELIG, 'v3'); dE.SG, dE.KK = d.SG, d.KK; dE.MC = MC
P20e, nv, tre = run_k1_variant(dE, b3)
K1['elig'] = summarize(P20e); NAVM['K1_short_elig'] = nv[0]
log('K1 elig done')
# U 平盤
dU = S.make_d(P, U, 'v3'); dU.SG, dU.KK = d.SG, d.KK; dU.LIMDN = S.uptick_limdn(P, P.LIMDN, BAN)
P20u, nv, tru = run_k1_variant(dU, b3, keep=True)
K1['uptick'] = summarize(P20u); NAVM['K1_short_uptick'] = nv[0]
viol = 0; nchk = 0
for si, tr in tru.items():
    for row in tr.itertuples():
        e = int(row.ent_t)
        if BAN[e]:
            nchk += 1
            if not (P.O[e, int(row.j)] >= P.REF[e, int(row.j)] - 1e-6):
                viol += 1
acc['A5'] = dict(n_entries_on_ban_days=nchk, violations=viol); acc['A5_ok'] = viol == 0
log('K1 uptick done A5', acc['A5'])
if not acc['A5_ok'] and not DRY2:
    res['acceptance'] = acc
    (SCR / 'stopped_acc.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    log('A5 不過，停止'); (HERE / 'run_log.txt').write_text('\n'.join(LOG) + '\n'); sys.exit(3)
# E＋U
dEU = S.make_d(P, U & ELIG, 'v3'); dEU.SG, dEU.KK = d.SG, d.KK; dEU.LIMDN = dU.LIMDN
P20eu, nv, _ = run_k1_variant(dEU, b3)
K1['elig_uptick'] = summarize(P20eu); NAVM['K1_short_elig_uptick'] = nv[0]
log('K1 elig+uptick done')
del dU, dEU; gc.collect()
# v2
dv2 = S.make_d(P, U, 'v2'); dv2.SG, dv2.KK = d.SG, d.KK
P20v2, nv, _ = run_k1_variant(dv2, BASE['v2'])
K1['v2'] = summarize(P20v2); NAVM['K1_short_v2'] = nv[0]
T._set_version('v3'); d.LIMUP, d.LIMDN = P.LIMUP, P.LIMDN
log('K1 v2 done')
# MASK
RTm = T.surge_rt('MASK')
dm = S.make_d(P, U, 'v3'); dm.SG, dm.KK, _ = S.signals(P, U, RTm)
P20mask, nv, _ = run_k1_variant(dm, b3)
K1['mask'] = summarize(P20mask); NAVM['K1_short_mask'] = nv[0]
del dm; gc.collect()
log('K1 mask done')
# 原切法對帳（原題起點 2016-02-01 前最後交易日；驗證窗 2021-12-30→2026-10-22，日曆天）
dO = S.make_d(P, U, 'v3'); dO.SG, dO.KK = d.SG, d.KK
dO.TA = int(np.flatnonzero(P.IDX < pd.Timestamp('2016-02-01'))[-1]); TBo = int(np.flatnonzero(P.IDX < pd.Timestamp('2022-01-01'))[-1])
rc = []
for si in S.SHIFTS:
    nav, tr, _ = C.k1_run(dO, K1C, si)
    yrs_ = (P.IDX[dO.TE] - P.IDX[TBo]).days / 365.25
    rc.append(float((nav[dO.TE] / nav[TBo]) ** (1 / yrs_) - 1))
K1['recon_original_window'] = dict(start=str(P.IDX[dO.TA].date()), valid=[str(P.IDX[TBo].date()), str(P.IDX[dO.TE].date())],
                                   short_cagr_cal=S.med_summary(rc), original_published=dict(median=-0.173, min=-0.218, max=-0.143))
log('K1 recon done')

# ---------------------------------------------------------------- K1 判定
m = P20m
v_tr = cnt(m, 'short', 'TR', 'CAGR'); ds_tr = cnt(m, 'combo_w0.3', 'TR', 'd_sharpe')
v_va = cnt(m, 'short', 'VA', 'CAGR'); ds_va = cnt(m, 'combo_w0.3', 'VA', 'd_sharpe'); dm_va = cnt(m, 'combo_w0.3', 'VA', 'd_maxDD')
v3_va = cnt(P20b[0.03], 'short', 'VA', 'CAGR')
v_fu = cnt(m, 'short', 'FULL', 'CAGR'); ds_fu = cnt(m, 'combo_w0.3', 'FULL', 'd_sharpe')
bear_med = {k: float(np.median(cnt(m, 'combo_w0.3', 'bears_d_mdd', k))) for k in BEARS}
nb = sum(v > 1e-12 for v in bear_med.values()); nb6 = sum(v > 1e-12 for k, v in bear_med.items() if k != '2008')
pos = lambda v: int((v > 1e-12).sum())
VER = dict(T=bool(np.median(v_tr) > 1e-12 and pos(ds_tr) >= 14), V1=pos(v_va) >= 15, V2=pos(ds_va) >= 15, V3=bool(np.median(dm_va) >= -0.02),
           V4=bool(np.median(v3_va) > 1e-12), F=bool(np.median(v_fu) > 1e-12 and pos(ds_fu) >= 15), B=bool(nb >= 5 and nb6 >= 4))
K1['verdict'] = dict(rules=VER, passed=bool(all(VER.values())),
                     numbers=dict(T_short_cagr_median=float(np.median(v_tr)), T_n_dsharpe_pos=pos(ds_tr), V1_n_short_pos=pos(v_va), V2_n_dsharpe_pos=pos(ds_va),
                                  V3_dmdd_median=float(np.median(dm_va)), V4_borrow3_short_median=float(np.median(v3_va)),
                                  F_short_cagr_median=float(np.median(v_fu)), F_n_dsharpe_pos=pos(ds_fu), B_bear_dmdd_median=bear_med, B_n=nb, B_n_ex2008=nb6),
                     border=dict(V3=abs(float(np.median(dm_va)) + 0.02) < 0.005))
log('K1 verdict', json.dumps(K1['verdict'], ensure_ascii=False))

# ---------------------------------------------------------------- K1 主路徑描述：空頭、水下期、逐年、集中度、交易
s0 = navm[0]; tr0 = trm[0]
cb0 = NAVM['K1_combo_w0.3']
desc = dict(yearly_short=LB.yearly(s0), yearly_combo_w03=LB.yearly(cb0), yearly_base=LB.yearly(b3), yearly_0050=LB.yearly(E50))
bb = LB.bears(b3)
uw = {}
for k in BEARS:
    pk, trd, rec, dep = S.underwater(b3, pd.Timestamp(bb[k]['trough']))
    sp = dict(peak=str(pk.date()), trough=str(trd.date()), recovered=(str(rec.date()) if rec is not None else None), base_depth=dep,
              combo_w03_depth_main=S.span_mdd(cb0, pk, rec), short_ret_main=S.span_ret(s0, pk, rec))
    dd_ = []; sr_ = []
    for si in S.SHIFTS:
        cbi = S.overlay(b3, navm[si], 0.3)
        dd_.append(S.span_mdd(cbi, pk, rec) - dep); sr_.append(S.span_ret(navm[si], pk, rec))
    sp['combo_w03_depth_diff_20'] = S.med_summary(dd_); sp['short_ret_20'] = S.med_summary(sr_)
    uw[k] = sp
desc['underwater'] = uw
lr = np.log(s0 / s0.shift(1)).fillna(0)
inb = np.zeros(len(lr), bool)
for k, (a, b) in LB.BEARS.items():
    inb |= (lr.index >= pd.Timestamp(a)) & (lr.index <= pd.Timestamp(b))
desc['short_log_ret'] = dict(total=float(lr.sum()), in_bears=float(lr[inb].sum()), outside=float(lr[~inb].sum()),
                             by_bear={k: float(lr.loc[a:b].sum()) for k, (a, b) in LB.BEARS.items()},
                             by_year={int(y): float(v) for y, v in lr.groupby(lr.index.year).sum().items()})
tr = tr0.copy(); tr['code'] = [str(P.COLS[j]) for j in tr['j']]
tr['ent'] = [str(P.IDX[t].date()) for t in tr['ent_t']]; tr['exit'] = [str(P.IDX[t].date()) for t in tr['exit_t']]
posr = tr['ret'].clip(lower=0)
top = tr.sort_values('ret', ascending=False)
bystock = tr.groupby('code')['ret'].sum().sort_values()
desc['trades'] = dict(n=int(len(tr)), win_rate=float((tr['ret'] > 0).mean()), mean=float(tr['ret'].mean()), median=float(tr['ret'].median()),
                      by_why=tr['why'].value_counts().to_dict(),
                      best5=top.head(5)[['code', 'ent', 'exit', 'ret']].to_dict('records'), worst5=top.tail(5)[['code', 'ent', 'exit', 'ret']].to_dict('records'),
                      top5pct_share_of_positive=float(top.head(max(1, len(tr) // 20))['ret'].clip(lower=0).sum() / posr.sum()),
                      stock_sum_ret_worst10=bystock.head(10).to_dict(), stock_sum_ret_best10=bystock.tail(10).to_dict(), n_stocks=int(bystock.size),
                      n_2008_2009=int((tr['ent_t'] < int(np.searchsorted(P.IDX.values, np.datetime64('2010-01-01')))).sum()))
# 漲停回補順延、跌停沒空成、停牌
rk = sorted(rowsK)
defer = []
for row in tr0.itertuples():
    if str(row.why).startswith('rebal'):
        f = [k for k in rk if k < row.exit_t]
        if f:
            defer.append(int(row.exit_t) - (f[-1] + 1))
defer = np.array(defer)
blocked = 0; noopen = 0; tried = 0
for k in rk:
    held = set(int(r.j) for r in tr0.itertuples() if r.ent_t <= k < r.exit_t)
    for j in rowsK[k]:
        if j in held:
            continue
        tried += 1
        o = P.O[k + 1, j] if k + 1 < P.T else np.nan
        if not (np.isfinite(o) and o > 0):
            noopen += 1
        elif o <= P.LIMDN[k + 1, j] + 1e-9:
            blocked += 1
desc['execution'] = dict(cover_deferred_n=int((defer > 0).sum()), cover_deferred_days_total=int(defer[defer > 0].sum()) if (defer > 0).any() else 0,
                         cover_deferred_max=int(defer.max()) if len(defer) else 0, n_rebal_covers=int(len(defer)),
                         stale_n=int(tr0['why'].astype(str).str.contains('stale').sum()),
                         entry_tries_new=tried, entry_blocked_limdn=blocked, entry_no_open=noopen)
# E 校準（2015 起位移 0 名單）
picks = [(k, j) for k in rk if k >= t_m for j in rowsK[k]]
desc['elig_calibration'] = dict(picks_2015on=len(picks), real_not_shortable=int(sum(not REAL[k, j] for k, j in picks)),
                                proxy_yes_real_no=int(sum(PROXY[k, j] and not REAL[k, j] for k, j in picks)),
                                proxy_no=int(sum(not PROXY[k, j] for k, j in picks)),
                                picks_pre2015=int(sum(len(rowsK[k]) for k in rk if k < t_m)),
                                pre2015_proxy_no=int(sum(not PROXY[k, j] for k in rk if k < t_m for j in rowsK[k])))
desc['candidates'] = dict(median=float(np.median(list(ncand.values()))), min=int(min(ncand.values())),
                          lowest5={str(P.IDX[k].date()): v for k, v in sorted(ncand.items(), key=lambda x: x[1])[:5]},
                          median_2008_2009=float(np.median([v for k, v in ncand.items() if P.IDX[k].year <= 2009])))
# 主路徑成績單（DSR 用 N）
desc['main_report'] = dict(short={k: S.brief_win(s0, k, S.N_TRIALS) for k in WK}, combo_w03={k: S.brief_win(cb0, k, S.N_TRIALS) for k in WK},
                           combo_w05={k: S.brief_win(NAVM['K1_combo_w0.5'], k, S.N_TRIALS) for k in WK},
                           base={k: S.brief_win(b3, k, S.N_TRIALS) for k in WK}, e0050={k: S.brief_win(E50, k) for k in WK},
                           bears=dict(short=LB.bears(s0), combo_w03=LB.bears(cb0), base=bb))
# DATA-05
gap = pd.read_csv(S.GAP, dtype={'code': str})
desc['data05'] = dict(gap_list_rows=int(len(gap)), verdict_counts=gap['verdict'].str[:12].value_counts().to_dict(), gap_list_sha=S.sha(S.GAP))
K1['main_path'] = desc
res['K1'] = K1
log('K1 desc done')
del P20b, P20x, P20z, P20e, P20u, P20eu, P20v2, P20mask; gc.collect()

# ---------------------------------------------------------------- K2
pre = C.K2Pre(d)
log('K2 pre done')


def run_k2(base, borrow=0.02, cost='strict', keep0=False):
    P20 = []; keep = None
    for off in S.SHIFTS:
        nL, tL, nS, tS = C.k2_run(d, pre, K2C, off, borrow=borrow, cost=cost)
        t0 = d.TA + off
        nL = np.array(nL, float); nS = np.array(nS, float); nL[:t0] = 1.0; nS[:t0] = 1.0
        assert np.nanmin(nL[d.TA:d.TE + 1]) > 0 and np.nanmin(nS[d.TA:d.TE + 1]) > 0
        sL, sS = S.ser(nL, d), S.ser(nS, d)
        dual = S.blend(sL, sS, 0.5)
        cb = S.blend(base, dual, 0.3)
        o = dict(long={k: S.brief_win(sL, k) for k in WK}, short={k: S.brief_win(sS, k) for k in WK}, dual={k: S.brief_win(dual, k) for k in WK})
        bbk = {k: S.brief_win(base, k) for k in WK}
        o['combo'] = {k: dict(CAGR=(c := S.brief_win(cb, k))['CAGR'], maxDD=c['maxDD'], sharpe=c['sharpe'], d_CAGR=c['CAGR'] - bbk[k]['CAGR'],
                              d_maxDD=c['maxDD'] - bbk[k]['maxDD'], d_sharpe=c['sharpe'] - bbk[k]['sharpe']) for k in WK}
        bc, bs = LB.bears(cb), LB.bears(base)
        o['combo_bears_d_mdd'] = {k: bc[k]['mdd'] - bs[k]['mdd'] for k in BEARS}
        bd = LB.bears(dual)
        o['dual_bears_ret'] = {k: bd[k]['seg_ret'] for k in BEARS}
        o['n_trades'] = dict(long=float(len(tL)), short=float(len(tS)))
        P20.append(o)
        if keep0 and off == 0:
            keep = (sL, sS, dual, cb, tL, tS)
    return P20, keep


K2 = {}
Q, keep = run_k2(b3, keep0=True)
K2['main'] = summarize(Q)
sL, sS, dual, cb2, tL, tS = keep
NAVM.update(K2_long=sL, K2_short=sS, K2_dual=dual, K2_combo=cb2)
log('K2 main done')
Q3, _ = run_k2(b3, borrow=0.03); K2['borrow3'] = summarize(Q3)
Q1, _ = run_k2(b3, borrow=0.01); K2['borrow1'] = summarize(Q1)
with S.CostX2():
    Qx, _ = run_k2(BASE['v3x2'])
K2['cost_x2'] = summarize(Qx)
Qz, _ = run_k2(b3, borrow=0.0, cost='zero'); K2['gross_zero'] = summarize(Qz)
log('K2 sens done')
dtr = cnt(Q, 'dual', 'TR', 'CAGR'); dva = cnt(Q, 'dual', 'VA', 'CAGR'); cva = cnt(Q, 'combo', 'VA', 'd_sharpe')
lva = cnt(Q, 'long', 'VA', 'CAGR'); sva = cnt(Q, 'short', 'VA', 'CAGR'); d3 = cnt(Q3, 'dual', 'VA', 'CAGR'); dfu = cnt(Q, 'dual', 'FULL', 'CAGR')
bm2 = {k: float(np.median(cnt(Q, 'combo_bears_d_mdd', k))) for k in BEARS}
nb2 = sum(v > 1e-12 for v in bm2.values())
VER2 = dict(T=bool(np.median(dtr) > 1e-12 and pos(dtr) >= 14), V1=pos(dva) >= 15, V2=pos(cva) >= 15, V3=bool(np.median(lva) > 1e-12 and np.median(sva) > 1e-12),
            V4=pos(d3) >= 15, F=bool(np.median(dfu) > 1e-12), B=nb2 >= 5)
K2['verdict'] = dict(rules=VER2, passed=bool(all(VER2.values())),
                     numbers=dict(T_dual_median=float(np.median(dtr)), T_n_pos=pos(dtr), V1_n_pos=pos(dva), V2_n_dsharpe_pos=pos(cva),
                                  V3_long_median=float(np.median(lva)), V3_short_median=float(np.median(sva)), V4_n_pos=pos(d3),
                                  F_dual_median=float(np.median(dfu)), B_bear_dmdd_median=bm2, B_n=nb2))
K2['main_path'] = dict(yearly_long=LB.yearly(sL), yearly_short=LB.yearly(sS), yearly_dual=LB.yearly(dual), yearly_combo=LB.yearly(cb2),
                       trades=dict(long=int(len(tL)), short=int(len(tS)), long_win=float((tL['ret'] > 0).mean()), short_win=float((tS['ret'] > 0).mean()),
                                   long_hold=float((tL['exit_t'] - tL['ent_t']).mean()), short_hold=float((tS['exit_t'] - tS['ent_t']).mean())),
                       bears=dict(dual=LB.bears(dual), short=LB.bears(sS), combo=LB.bears(cb2)),
                       report=dict(dual={k: S.brief_win(dual, k, S.N_TRIALS) for k in WK}, combo={k: S.brief_win(cb2, k, S.N_TRIALS) for k in WK}))
res['K2'] = K2
log('K2 verdict', json.dumps(K2['verdict'], ensure_ascii=False))
res['K3'] = dict(status='做不到（長期版不做）', reason='權證逐日歷史沒有來源（DATA_MAP 第十二節）；原 K3 為 BS 合成、隱波倍數無法校準。')

# ---------------------------------------------------------------- 輸出
res['acceptance'] = acc
res['acceptance_all_ok'] = bool(all(v for k, v in acc.items() if k.endswith('_ok')))
res['meta'].update(runtime_s=round(time.time() - t00), maxrss_mb=rss(), months=len(MONTHS))
pd.DataFrame({k: (v.reindex(IDXB) if isinstance(v, pd.Series) else v) for k, v in NAVM.items()}, index=IDXB).round(6).to_csv(OUT / 'nav_main.csv.gz')
(OUT / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
log('done', res['meta'])
(OUT / 'run_log.txt').write_text('\n'.join(LOG) + '\n')
