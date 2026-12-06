#!/usr/bin/env python3
"""LONG-S51：原 S51「每檔多押一點（S70_D8／S80_D10／S100_D12）」搬到 2008-01～2026-10 長期帳戶重跑。
用法：python3 -I -B run_long_s51.py          正式（只跑一次：results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
      python3 -I -B run_long_s51.py --dry    乾跑（3 個候選全部換成現行參數，只寫 scratchpad；PREREG 驗收 K4）
規格與判定見 PREREG.txt。用 agents/long_tool/longtool.py（不改工具、不改任何既有檔）。掛勾程式碼全部在本檔（make_ban、fresh_selector）。"""
import sys, json, time, hashlib, gc
from pathlib import Path
import numpy as np, pandas as pd

DRY = '--dry' in sys.argv
HERE = Path(__file__).resolve().parent
AG = HERE.parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與登記的 sha256 不符'
if DRY:
    OUT = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s51_dry')
    OUT.mkdir(parents=True, exist_ok=True)
else:
    OUT = HERE
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：本題 run 只跑一次'
    _code = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().splitlines() if l.strip())
    assert _code.get('run_long_s51.py') == sha(Path(__file__)), '程式與 CODE.sha256 不符'

sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                           # noqa: E402
LB = T.LB
t_start = time.time()

N_LEDGER, N_RESERVE, N_CELLS = 4277, 10, 3
N_TRIALS = N_LEDGER + N_RESERVE + N_CELLS                      # 4,290（PREREG 第九節）
_last = (AG / 'data_monitor' / 'trial_ledger.csv').read_text().strip().splitlines()[-1].split(',')
assert int(_last[2]) == N_LEDGER, f'trial_ledger 最後一列不是 {N_LEDGER}：{_last}'

P, U = T.panel()
T0 = int(P.t0)

CUR = 'S70_D10'
CANDS = {'C1': 'S70_D8', 'C2': 'S80_D10', 'C3': 'S100_D12'}
CELLS = list(CANDS.values())
CFGS = [CUR] + CELLS
PARAMS = {CUR: {}, 'S70_D8': dict(sat_w=0.7, div=8), 'S80_D10': dict(sat_w=0.8, div=10), 'S100_D12': dict(sat_w=1.0, div=12)}
if DRY:                                                        # K4：候選全部換成現行
    PARAMS = {c: {} for c in CFGS}
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
SHIFTS = (0, 1, 2, 3)
VALID0 = pd.Timestamp('2019-01-01')


def run_cfg(cfg, **kw):
    return T.run(**PARAMS[cfg], **kw)


def same(a, b):
    return bool(np.array_equal(a.nav.to_numpy(), b.nav.to_numpy()) and len(a.trades) == len(b.trades))


def make_ban(ban):
    """entry 掛勾工廠（每次 run 重建）。ban＝{欄號: [(進場列, 出場列), ...]}（常數）。
    只讀 c.order 與 c.t（執行日列號）；回傳 c.order 中「不在禁買區間」的子集合（順序不變）。cnt 只計數。"""
    cnt = dict(calls=0, removed=0)

    def entry(c):
        cnt['calls'] += 1
        keep = [j for j in c.order if not any(a <= c.t <= b for a, b in ban.get(int(j), ()))]
        cnt['removed'] += len(c.order) - len(keep)
        return keep
    return entry, cnt


def fresh_selector(c):
    """重新起跑（描述）：訊號日 < 2019-01-01 不買個股（回傳 []，錢照引擎掃進 0050），之後照原版（None）。只讀 c.date。"""
    return [] if c.date < VALID0 else None


# ------------------------------------------------------------------ 驗收（只比陣列與計數，不印報酬）
acc = {}
base_main = T.run()
BASE_VAR = {}
for (ver, cst), r in ((('v3', 'strict'), base_main), (('v3', 'x2'), None), (('v2', 'strict'), None)):
    if r is None:
        r = T.run(version=ver, cost=cst)
    b = LB.load_base(ver, cst)
    d = r.daily
    assert len(d) == len(b) == 4618 and (d.index == b.index).all()
    nd = int((d['navC'].round(2) != b['navC'].round(2)).sum())
    ro = d['navO'].iloc[1:].to_numpy(); bo = b['navO'].iloc[1:].to_numpy()
    rel_o = float(np.nanmax(np.abs(ro / bo - 1)))
    rel_s = float(np.nanmax(np.abs(d['stockfrac'].to_numpy() - b['stockfrac'].to_numpy())))
    acc[f'K0_{ver}_{cst}'] = dict(navC_days_diff=nd, navO_maxrel=rel_o, stockfrac_maxabs=rel_s, final=round(float(r.nav.iloc[-1]), 2))
    assert nd == 0 and rel_o < 1e-12 and rel_s < 1e-12, f'驗收 K0 {ver} {cst} 失敗'
    BASE_VAR[f'{ver}_{cst}'] = r
assert acc['K0_v3_strict']['final'] == 52939143.42, '驗收 K0 期末不符'
r = T.run(sat_w=0.7, div=10)
acc['K1_explicit_params_bitwise'] = same(r, base_main)
assert acc['K1_explicit_params_bitwise'], '驗收 K1 失敗'
del r
r = T.run(entry=lambda c: c.order)
acc['K2_entry_identity_cur'] = same(r, base_main); del r
f, _ = make_ban({})
r = T.run(entry=f)
acc['K2_entry_emptyban_cur'] = same(r, base_main); del r
c1 = 'S70_D8'
r0 = run_cfg(c1); r1 = run_cfg(c1, entry=lambda c: c.order)
acc['K2_entry_identity_C1'] = same(r0, r1); del r0, r1
assert acc['K2_entry_identity_cur'] and acc['K2_entry_emptyban_cur'] and acc['K2_entry_identity_C1'], '驗收 K2 失敗'
gc.collect()
acc['ok_pre'] = True
print('驗收 K0～K2 通過', json.dumps(acc, ensure_ascii=False), f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)

# ------------------------------------------------------------------ 主口徑 20 條路徑（v3、嚴成本、B2）
TV = dict(train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), p1=('2008-01', '2015-06'), p2=('2015-07', '2018-12'),
          full=('2008-01', '2026-10'), v1921=('2019-01', '2021-12'), v2226=('2022-01', '2026-10'))
STATK = ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'blk_nocash', 'blk_cap', 'skip_cash', 'shrunk', 'noslot', 'blk_dropped', 'rb_up', 'rb_down', 'e50_orders')


def cagr_ex_year(nav, a, b, year):
    """窗內日報酬剔除某曆年各日後連乘，245 日年化（描述）。"""
    w = LB.window(nav, a, b)
    s = nav.loc[w['base']:w['end']]
    r = s.pct_change().iloc[1:]
    r = r[r.index.year != year]
    return float((1 + r).prod() ** (245 / len(r)) - 1)


def path_metrics(nav):
    o = {}
    for k, (a, b) in TV.items():
        w = LB.window(nav, a, b)
        o[k] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], calmar=w['calmar'], sharpe=w['sharpe'])
    o['full']['CAGR_cal'] = LB.window(nav, '2008-01', '2026-10')['CAGR_cal']
    o['valid']['CAGR_ex2020'] = cagr_ex_year(nav, '2019-01', '2026-10', 2020)
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    return o


def weight(r):
    d = r.daily
    m = d['npos'] > 0
    return dict(avg_stockfrac=float(d['stockfrac'].mean()), avg_npos=float(d['npos'].mean()),
                avg_weight_per_stock=float((d['stockfrac'][m] / d['npos'][m]).mean()))


def pinfo(r):
    return dict(n_trades=int(len(r.trades)), hook_warning_counts=dict(r.hook_warning_counts), final_nav=float(r.nav.iloc[-1]),
                stats={k: r.stats[k] for k in STATK if k in r.stats})


PATHS = {}; NAVP = {}; MAINRES = {}
for cfg in CFGS:
    PATHS[cfg] = {}
    for s in SHIFTS:
        for cap in CAPS:
            r = base_main if (cfg == CUR and s == 0 and cap == 1e6) else run_cfg(cfg, shift=s, capital=cap)
            key = f'{int(cap / 1e4)}萬|+{s}'
            m = path_metrics(r.nav); m.update(pinfo(r))
            PATHS[cfg][key] = m
            NAVP[f'{cfg}|{key}'] = r.nav.round(2)
            if s == 0 and cap == 1e6:
                MAINRES[cfg] = r
            else:
                del r
            gc.collect()
    print('路徑', cfg, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
KEYS = list(PATHS[CUR])


def pdiff(A, B, seg, met='CAGR'):
    """逐條配對差（A − B，百分點）。A、B＝{路徑: metrics}。"""
    return np.array([(A[p][seg][met] - B[p][seg][met]) * 100 for p in KEYS])


def bdiff(A, B, bear):
    return np.array([(A[p]['bears'][bear] - B[p]['bears'][bear]) * 100 for p in KEYS])


def summ(x, thr=0.0):
    return dict(median=float(np.median(x)), min=float(x.min()), max=float(x.max()), n_pos=int((x > 1e-12).sum()), n_ge025=int((x >= 0.25).sum()),
                n_ge_thr=int((x >= thr).sum()))


# ------------------------------------------------------------------ 訓練段選擇（PREREG 第五節）
med = lambda c, seg, met='CAGR': float(np.median([PATHS[c][p][seg][met] for p in KEYS]))
SEL = dict(cur_train_median=med(CUR, 'train'), cur_train_dd_median=med(CUR, 'train', 'maxDD'), cands={})
for cid, c in CANDS.items():
    d = pdiff(PATHS[c], PATHS[CUR], 'train')
    SEL['cands'][cid] = dict(cell=c, train_median=med(c, 'train'), train_dd_median=med(c, 'train', 'maxDD'),
                             median_minus_cur_pp=(med(c, 'train') - SEL['cur_train_median']) * 100,
                             dd_median_minus_cur_pp=(med(c, 'train', 'maxDD') - SEL['cur_train_dd_median']) * 100,
                             paired_train=summ(d), paired_train_dd=summ(pdiff(PATHS[c], PATHS[CUR], 'train', 'maxDD')),
                             paired_train_calmar_median=float(np.median(pdiff(PATHS[c], PATHS[CUR], 'train', 'calmar') / 100)),
                             paired_train_bears={b: summ(bdiff(PATHS[c], PATHS[CUR], b)) for b in ('2008', '2011', '2015', '2018')},
                             paired_p1=summ(pdiff(PATHS[c], PATHS[CUR], 'p1')), paired_p2=summ(pdiff(PATHS[c], PATHS[CUR], 'p2')))
order = sorted(CANDS, key=lambda k: (-SEL['cands'][k]['train_median'], -SEL['cands'][k]['paired_train']['n_ge025'], list(CANDS).index(k)))
TOP = order[0]; TOPC = CANDS[TOP]; tc = SEL['cands'][TOP]
SEL['order'] = order; SEL['top'] = TOP; SEL['top_cell'] = TOPC
SEL['cond_return_ge_cur_plus1'] = bool(tc['median_minus_cur_pp'] >= 1.0)
SEL['cond_dd_not_deeper_than_cur_minus2'] = bool(tc['dd_median_minus_cur_pp'] >= -2.0)
SEL['selected'] = TOP if (SEL['cond_return_ge_cur_plus1'] and SEL['cond_dd_not_deeper_than_cur_minus2']) else '不改'
SEL['frozen'] = TOP; SEL['frozen_cell'] = TOPC
SEL['T0_paired_median_pp'] = tc['paired_train']['median']; SEL['T0_n_ge025'] = tc['paired_train']['n_ge025']
SEL['T0_pass'] = bool(tc['paired_train']['median'] >= 1.0 and tc['paired_train']['n_ge025'] >= 14)
print('訓練段選擇', SEL['selected'], '凍結', TOPC, 'T0', SEL['T0_pass'], flush=True)

# ------------------------------------------------------------------ 驗證段（PREREG 第六節）
VB = ('2020上半', '2022', '2024-07～2025-04')


def vstats(c):
    dv = pdiff(PATHS[c], PATHS[CUR], 'valid')
    o = dict(paired_valid=summ(dv), paired_valid_dd=summ(pdiff(PATHS[c], PATHS[CUR], 'valid', 'maxDD')),
             paired_valid_calmar=summ(pdiff(PATHS[c], PATHS[CUR], 'valid', 'calmar') / 100),
             paired_v1921=summ(pdiff(PATHS[c], PATHS[CUR], 'v1921')), paired_v2226=summ(pdiff(PATHS[c], PATHS[CUR], 'v2226')),
             paired_valid_ex2020=summ(pdiff(PATHS[c], PATHS[CUR], 'valid', 'CAGR_ex2020')),
             paired_full=summ(pdiff(PATHS[c], PATHS[CUR], 'full')), paired_full_dd=summ(pdiff(PATHS[c], PATHS[CUR], 'full', 'maxDD')),
             paired_bears={b: summ(bdiff(PATHS[c], PATHS[CUR], b)) for b in LB.BEARS})
    o['V1'] = bool(o['paired_valid']['n_pos'] >= 15)
    o['V2'] = bool(o['paired_valid']['median'] >= 2.0)
    o['V4'] = bool(all(o['paired_bears'][b]['median'] >= -2.0 for b in VB))
    return o


VAL = {c: vstats(c) for c in CELLS}


def top5_ban(r):
    lg = r.trades_j
    x = lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= VALID0)].sort_values('pnl', ascending=False).head(5)
    return x


x_cur = top5_ban(MAINRES[CUR]); x_frz = top5_ban(MAINRES[TOPC])
BAN = {}
for x in (x_cur, x_frz):
    for y in x.itertuples():
        iv = (int(y.ent_t), int(y.exit_t))
        if iv not in BAN.setdefault(int(y.j), []):
            BAN[int(y.j)].append(iv)
ban_desc = dict(cur=[dict(code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()), ret=float(y.ret), pnl=float(y.pnl)) for y in x_cur.itertuples()],
                frozen=[dict(code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()), ret=float(y.ret), pnl=float(y.pnl)) for y in x_frz.itertuples()],
                union={str(P.COLS[j]): [[str(P.IDX[a].date()), str(P.IDX[b].date())] for a, b in v] for j, v in BAN.items()})
V3P = {CUR: {}, TOPC: {}}; K3 = dict(violations=0, removed_total=0)
for c in (CUR, TOPC):
    for s in SHIFTS:
        for cap in CAPS:
            f, cnt = make_ban(BAN)
            r = run_cfg(c, shift=s, capital=cap, entry=f)
            lg = r.trades_j
            for j, ivs in BAN.items():
                for a, b in ivs:
                    K3['violations'] += int(((lg['j'] == j) & (lg['ent_t'] >= a) & (lg['ent_t'] <= b)).sum())
            K3['removed_total'] += cnt['removed']
            key = f'{int(cap / 1e4)}萬|+{s}'
            V3P[c][key] = dict(valid=dict(CAGR=LB.window(r.nav, '2019-01', '2026-10')['CAGR']), removed=cnt['removed'],
                               hook_warning_counts=dict(r.hook_warning_counts))
            del r; gc.collect()
assert K3['violations'] == 0, '驗收 K3 失敗'
acc['K3'] = K3
d3 = pdiff(V3P[TOPC], V3P[CUR], 'valid')
VAL[TOPC]['V3_paired_valid'] = summ(d3)
VAL[TOPC]['V3'] = bool(np.median(d3) > 0)
VAL[TOPC]['V3_ban'] = ban_desc
print('V3 完成', f'{time.time()-t_start:.0f}s', flush=True)

fv = VAL[TOPC]
OVERALL = dict(selected=SEL['selected'], frozen_cell=TOPC, T0=SEL['T0_pass'], V1=fv['V1'], V2=fv['V2'], V3=fv['V3'], V4=fv['V4'])
OVERALL['pass_all'] = bool(SEL['selected'] != '不改' and all(OVERALL[k] for k in ('T0', 'V1', 'V2', 'V3', 'V4')))
OVERALL['verdict'] = ('長期支持：每檔多押（' + TOPC + '）仍只列為風險偏好選項，不改 SURGE 正式規則') if OVERALL['pass_all'] else '長期不支持'
print('判定', json.dumps(OVERALL, ensure_ascii=False), flush=True)

# ------------------------------------------------------------------ 主跑 report＋敏感度（bench＝同口徑現行，規則 10）
REPORTS = {}; NAVM = {}; MAINSTATS = {}
VARIANTS = [('v3_strict', dict()), ('v3_x2', dict(cost='x2')), ('v2_strict', dict(version='v2'))]
for vname, vkw in VARIANTS:
    bnav = BASE_VAR[vname].nav
    for cfg in CFGS:
        if vname == 'v3_strict':
            r = MAINRES[cfg]
        elif cfg == CUR:
            r = BASE_VAR[vname]
        else:
            r = run_cfg(cfg, **vkw)
        rep = T.report(r, N_TRIALS, bench=bnav)
        REPORTS[f'{cfg}|{vname}'] = rep
        NAVM[f'{cfg}|{vname}'] = r.nav.round(2)
        MAINSTATS[f'{cfg}|{vname}'] = dict(pinfo(r), weight=weight(r), meta={k: v for k, v in r.meta.items() if k not in ('runtime_s', 'maxrss_mb')})
        if vname != 'v3_strict' and cfg != CUR:
            del r
        gc.collect()
    print('敏感度', vname, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
REP0050 = T.report(T.bench_nav(), N_TRIALS, bench=None)

# 成本 ×2 的 20 條（凍結格與現行）
X2P = {CUR: {}, TOPC: {}}
for c in (CUR, TOPC):
    for s in SHIFTS:
        for cap in CAPS:
            r = run_cfg(c, shift=s, capital=cap, cost='x2')
            X2P[c][f'{int(cap / 1e4)}萬|+{s}'] = dict(path_metrics(r.nav), **pinfo(r))
            del r; gc.collect()
X2SUM = {seg: summ(pdiff(X2P[TOPC], X2P[CUR], seg)) for seg in ('train', 'valid', 'full')}
X2SUM['valid_dd'] = summ(pdiff(X2P[TOPC], X2P[CUR], 'valid', 'maxDD'))
X2SUM['train_dd'] = summ(pdiff(X2P[TOPC], X2P[CUR], 'train', 'maxDD'))
print('x2 路徑', f'{time.time()-t_start:.0f}s', flush=True)

# 重新起跑（原協定口徑，描述）
b50 = T.bench_nav()
d_pre = b50.index[b50.index < VALID0][-1]
FX = float(b50.loc[d_pre] / b50.iloc[0])
FRP = {CUR: {}, TOPC: {}}
for c in (CUR, TOPC):
    for s in SHIFTS:
        for cap in CAPS:
            r = run_cfg(c, shift=s, capital=cap / FX, selector=fresh_selector)
            pre_tr = int((pd.to_datetime(r.trades['ent_date']) < VALID0).sum()) if len(r.trades) else 0
            w = LB.window(r.nav, '2019-01', '2026-10')
            FRP[c][f'{int(cap / 1e4)}萬|+{s}'] = dict(valid=dict(CAGR=w['CAGR'], maxDD=w['maxDD']), nav_at_base=float(r.nav.loc[d_pre]),
                                                      trades_before_2019=pre_tr, hook_warning_counts=dict(r.hook_warning_counts))
            assert pre_tr == 0, '重新起跑：2019 前不該有個股交易'
            del r; gc.collect()
FRSUM = dict(factor=FX, base_date=str(d_pre.date()), valid=summ(pdiff(FRP[TOPC], FRP[CUR], 'valid')),
             valid_dd=summ(pdiff(FRP[TOPC], FRP[CUR], 'valid', 'maxDD')),
             cur_valid_median=float(np.median([FRP[CUR][p]['valid']['CAGR'] for p in KEYS])),
             frz_valid_median=float(np.median([FRP[TOPC][p]['valid']['CAGR'] for p in KEYS])),
             nav_at_base_range=[float(min(FRP[CUR][p]['nav_at_base'] for p in KEYS)), float(max(FRP[CUR][p]['nav_at_base'] for p in KEYS))])
print('重新起跑', f'{time.time()-t_start:.0f}s', flush=True)

# 容量（1,000 萬，描述）
CAPA = {}
for c in CFGS:
    CAPA[c] = {}
    for s in SHIFTS:
        r = run_cfg(c, shift=s, capital=1e7)
        st = r.stats
        CAPA[c][f'+{s}'] = dict(blk_cap=int(st['blk_cap']), n_buy=int(st['n_buy']), blk_min=int(st['blk_min']),
                                rate_approx=float(st['blk_cap'] / max(st['n_buy'] + st['blk_min'], 1)))
        del r; gc.collect()
    CAPA[c]['mean_rate_approx'] = float(np.mean([CAPA[c][f'+{s}']['rate_approx'] for s in SHIFTS]))
print('容量', f'{time.time()-t_start:.0f}s', flush=True)

# 20 條統計
PATHMED = {}
for c in CFGS:
    PATHMED[c] = {}
    for seg in TV:
        cg = [PATHS[c][p][seg]['CAGR'] for p in KEYS]; md = [PATHS[c][p][seg]['maxDD'] for p in KEYS]
        PATHMED[c][seg] = dict(CAGR_median=float(np.median(cg)), CAGR_min=float(min(cg)), CAGR_max=float(max(cg)),
                               maxDD_median=float(np.median(md)), maxDD_worst=float(min(md)), maxDD_best=float(max(md)))
    PATHMED[c]['full']['CAGR_cal_median'] = float(np.median([PATHS[c][p]['full']['CAGR_cal'] for p in KEYS]))
    PATHMED[c]['bears_median'] = {b: float(np.median([PATHS[c][p]['bears'][b] for p in KEYS])) for b in LB.BEARS}
    PATHMED[c]['stats_total'] = {k: int(sum(PATHS[c][p]['stats'].get(k, 0) for p in KEYS)) for k in STATK}
    PATHMED[c]['hook_warning_total'] = {}
    for p in KEYS:
        for k, v in PATHS[c][p]['hook_warning_counts'].items():
            PATHMED[c]['hook_warning_total'][k] = PATHMED[c]['hook_warning_total'].get(k, 0) + int(v)
HOOKW_TOTAL = {}
for blk in [PATHS, V3P, X2P, FRP]:
    for cc in blk.values():
        for m in cc.values():
            for k, v in m['hook_warning_counts'].items():
                HOOKW_TOTAL[k] = HOOKW_TOTAL.get(k, 0) + int(v)
for m in MAINSTATS.values():
    for k, v in m['hook_warning_counts'].items():
        HOOKW_TOTAL[k] = HOOKW_TOTAL.get(k, 0) + int(v)

# 與 LONG-S8 對照（只讀 long_s8/results.json）
S8C = None
s8f = AG / 'long_s8' / 'results.json'
if s8f.exists():
    s8 = json.loads(s8f.read_text())
    pts = {}
    for c, rr in s8['main_stats'].items():
        cfg, v = c.split('|')
        if v != 'v3_strict':
            continue
        rp = s8['reports'][c]
        pts['S8:' + cfg] = dict(weight_pct=rr['weight']['avg_weight_per_stock'] * 100, avg_stockfrac=rr['weight']['avg_stockfrac'],
                                train_CAGR=rp['train_valid']['訓練_2008-01～2018-12']['CAGR'], valid_CAGR=rp['train_valid']['驗證_2019-01～2026-10']['CAGR'],
                                full_CAGR=rp['seg']['全期']['CAGR'], full_maxDD=rp['seg']['全期']['maxDD'],
                                valid_maxDD=rp['train_valid']['驗證_2019-01～2026-10']['maxDD'],
                                bears={b: rp['bears'][b]['mdd'] for b in LB.BEARS},
                                path_full_maxDD_median=s8['path_medians'][cfg]['full']['maxDD_median'],
                                path_valid_maxDD_median=s8['path_medians'][cfg]['valid']['maxDD_median'],
                                path_full_CAGR_median=s8['path_medians'][cfg]['full']['CAGR_median'])
    for c in CFGS:
        rp = REPORTS[f'{c}|v3_strict']; w = MAINSTATS[f'{c}|v3_strict']['weight']
        pts['S51:' + c] = dict(weight_pct=w['avg_weight_per_stock'] * 100, avg_stockfrac=w['avg_stockfrac'],
                               train_CAGR=rp['train_valid']['訓練_2008-01～2018-12']['CAGR'], valid_CAGR=rp['train_valid']['驗證_2019-01～2026-10']['CAGR'],
                               full_CAGR=rp['seg']['全期']['CAGR'], full_maxDD=rp['seg']['全期']['maxDD'],
                               valid_maxDD=rp['train_valid']['驗證_2019-01～2026-10']['maxDD'],
                               bears={b: rp['bears'][b]['mdd'] for b in LB.BEARS},
                               path_full_maxDD_median=PATHMED[c]['full']['maxDD_median'], path_valid_maxDD_median=PATHMED[c]['valid']['maxDD_median'],
                               path_full_CAGR_median=PATHMED[c]['full']['CAGR_median'])
    xs = np.array([p['weight_pct'] for p in pts.values()])
    fit = {}
    for nm in ('path_full_maxDD_median', 'path_valid_maxDD_median', 'path_full_CAGR_median'):
        ys = np.array([p[nm] * 100 for p in pts.values()])
        b1, b0 = np.polyfit(xs, ys, 1)
        fit[nm] = dict(intercept=float(b0), slope=float(b1), r2=float(np.corrcoef(xs, ys)[0, 1] ** 2))
    S8C = dict(points=pts, fit_vs_weight_pct=fit, s8_prereg_sha256=s8.get('prereg_sha256'))

S139 = json.loads((AG / 'long_base_v3' / 's139_on_v3.json').read_text())['tables']['v3|strict|A']

# ------------------------------------------------------------------ 輸出
pd.DataFrame(NAVM).to_csv(OUT / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(NAVP).to_csv(OUT / 'nav_paths_v3.csv.gz', index_label='date')
res = dict(id='LONG-S51' + ('（乾跑）' if DRY else ''), dry=DRY, prereg_sha256=sha(HERE / 'PREREG.txt'), code_sha256=sha(Path(__file__)), n_trials=N_TRIALS,
           n_trials_note=f'{N_LEDGER}（trial_ledger 最後一列 LONG-S30）＋LONG-S38 預留 {N_RESERVE}＋本題 {N_CELLS} 格；總監依實際更正',
           cands=CANDS, current=CUR, params=PARAMS, acceptance=acc, selection=SEL, validation=VAL, overall=OVERALL,
           reports=REPORTS, report_0050=REP0050, s139_A_v3_quoted=S139, main_stats=MAINSTATS, path_medians=PATHMED,
           x2_paths_summary=X2SUM, fresh_restart_summary=FRSUM, capacity_1e7=CAPA, long_s8_compare=S8C, hook_warning_total=HOOKW_TOTAL,
           paths=PATHS, path_keys=KEYS, v3_paths=V3P, x2_paths=X2P, fresh_paths=FRP,
           engine_sha=T.SRC_SHA, runtime_s=round(time.time() - t_start, 1), maxrss_mb=T.rss_mb())
(OUT / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
print('done', res['runtime_s'], 's', res['maxrss_mb'], 'MB')
