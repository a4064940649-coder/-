#!/usr/bin/env python3
"""LONG-S67：原 S67「名單只有 1～2 檔怎麼辦（C1 少檔月加倍／C2 少檔月不買／C3 少檔月放寬 RET20 到 5% 補到 3 檔）」搬到 2008-01～2026-10 長期帳戶重跑。
用法：python3 -I -B run_long_s67.py          正式（只跑一次：results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
      python3 -I -B run_long_s67.py --dry    乾跑（3 個候選全部換成恆等掛勾，只寫 scratchpad；PREREG 驗收 K4）
規格與判定見 PREREG.txt。用 agents/long_tool/longtool.py（不改工具、不改任何既有檔）。掛勾程式碼全部在本檔（make_c1、make_c2、make_c3、make_ban）。"""
import sys, json, time, hashlib, gc
from pathlib import Path
import numpy as np, pandas as pd

DRY = '--dry' in sys.argv
HERE = Path(__file__).resolve().parent
AG = HERE.parent
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與登記的 sha256 不符'
if DRY:
    OUT = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_s67/dry')
    OUT.mkdir(parents=True, exist_ok=True)
else:
    OUT = HERE
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：本題 run 只跑一次'
    _code = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().splitlines() if l.strip())
    assert _code.get('run_long_s67.py') == sha(Path(__file__)), '程式與 CODE.sha256 不符'

sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                           # noqa: E402
from longtool import s10lib                                    # noqa: E402
LB = T.LB
t_start = time.time()

N_LEDGER, N_RESERVE, N_CELLS = 4296, 45, 3
N_TRIALS = N_LEDGER + N_RESERVE + N_CELLS                      # 4,344（PREREG 第九節）
_last = (AG / 'data_monitor' / 'trial_ledger.csv').read_text().strip().splitlines()[-1].split(',')
assert int(_last[2]) == N_LEDGER, f'trial_ledger 最後一列不是 {N_LEDGER}：{_last}'

# 成本 ×1.25（記憶體內加鍵，同 MON-15 cost_curve 寫法；不改任何檔）
T.COSTS['strict_x125'] = dict(cmult=1.25, xslip=0.003, oddx=0.0)
T.COST_KEYS['x125'] = 'strict_x125'

P, U = T.panel()
T0 = int(P.t0)
RT = T.surge_rt('B2')

CUR = 'CUR'
CANDS = {'C1': 'C1_double', 'C2': 'C2_skip', 'C3': 'C3_fill3'}
CELLS = list(CANDS.values())
CFGS = [CUR] + CELLS
FEW, C1_MULT, C1_CAP, C3_LO, C3_HI, C3_FILL, DEPTH = 2, 2.0, 0.14, 0.05, 0.10, 3, 10
CAPS = (6e5, 8e5, 1e6, 1.5e6, 2e6)
SHIFTS = (0, 1, 2, 3)
VALID0 = pd.Timestamp('2019-01-01')

# 少檔訊號列（各位移；只用 make_signal_s10，與 run 內部同一個函式）
FEWK = {}; FEW12_T = {}; NTGT = {}
for s in SHIFTS:
    sg = s10lib.make_signal_s10(P, U, RT, shift=s)
    NTGT[s] = {int(x['k']): int(x['n_tgt']) for x in sg['info']}
    FEWK[s] = {k for k, n in NTGT[s].items() if n <= FEW}
    FEW12_T[s] = frozenset(k + 1 for k, n in NTGT[s].items() if 1 <= n <= FEW)
    del sg
gc.collect()


# ------------------------------------------------------------------ 掛勾工廠（每次 run 重建）
def make_c1(shift, identity=False):
    """C1 size 掛勾。只讀 c.t、c.u、c.nav_hist[-1]（前一天收盤淨值）＋常數集合 FEW12_T[shift]。identity＝True：一律回傳 c.u（K1／乾跑）。"""
    fewt = FEW12_T[shift]; cnt = dict(few=0, other=0)

    def size(c):
        if c.t in fewt:
            cnt['few'] += 1
            return c.u if identity else min(C1_MULT * c.u, C1_CAP * float(c.nav_hist[-1]))
        cnt['other'] += 1
        return c.u
    return dict(size=size), cnt


def make_c2(identity=False):
    """C2 selector：名單 ≤2 檔回傳 []（不買新股），否則 None。只讀 c.default_targets。identity＝True：門檻 −1（永遠 None）。"""
    thr = -1 if identity else FEW
    cnt = dict(cleared=0)

    def sel(c):
        if len(c.default_targets) <= thr:
            cnt['cleared'] += 1
            return []
        return None
    return dict(selector=sel), cnt


def make_c3(identity=False):
    """C3 selector：名單 ≤2 檔時，同一批前 10 名中 5% < RET20 ≤ 10% 者依 SURGE 補到 3 檔。只讀 c.default_targets、c.ranked_ma、c.k、P.RET20[c.k]。
    回傳依 pool（SURGE 分數）順序。identity＝True：補 0 檔（回傳原名單，仍走 selector 改寫路徑）。"""
    fill = 0 if identity else C3_FILL
    rec = {}

    def sel(c):
        dt = [int(j) for j in c.default_targets]
        if len(dt) > FEW:
            return None
        pool = np.asarray(c.ranked_ma[:DEPTH], dtype=int)
        r20 = P.RET20[c.k]
        with np.errstate(invalid='ignore'):
            tg = pool[r20[pool] > C3_HI]
            ex = pool[(r20[pool] > C3_LO) & ~(r20[pool] > C3_HI)]
        assert set(int(j) for j in tg) == set(dt), 'C3 名單重建不符'
        add = [int(j) for j in ex[:max(fill - len(tg), 0)]]
        rec[int(c.k)] = [str(P.COLS[j]) for j in add]
        keep = set(dt) | set(add)
        return [int(j) for j in pool if int(j) in keep]
    return dict(selector=sel), rec


def make_ban(ban):
    """entry 掛勾（V3 禁買；同 LONG-S51）。ban＝{欄號: [(進場列, 出場列), ...]}（常數）。只讀 c.order 與 c.t。"""
    cnt = dict(calls=0, removed=0)

    def entry(c):
        cnt['calls'] += 1
        keep = [j for j in c.order if not any(a <= c.t <= b for a, b in ban.get(int(j), ()))]
        cnt['removed'] += len(c.order) - len(keep)
        return keep
    return entry, cnt


def fresh_wrap(sel):
    """重新起跑：訊號日 < 2019-01-01 回傳 []，之後交給 sel（None＝照原版）。只讀 c.date。"""
    def f(c):
        if c.date < VALID0:
            return []
        return sel(c) if sel is not None else None
    return f


def hooks_for(cfg, shift, identity=False):
    if cfg == CUR:
        return {}, None
    if cfg == 'C1_double':
        return make_c1(shift, identity)
    if cfg == 'C2_skip':
        return make_c2(identity)
    if cfg == 'C3_fill3':
        return make_c3(identity)
    raise ValueError(cfg)


def run_cfg(cfg, shift=0, capital=1e6, entry=None, fresh=False, identity=DRY, **kw):
    hk, info = hooks_for(cfg, shift, identity)
    hk = dict(hk)
    if fresh:
        hk['selector'] = fresh_wrap(hk.get('selector'))
    if entry is not None:
        hk['entry'] = entry
    r = T.run(shift=shift, capital=capital, **hk, **kw)
    r.hinfo = info; r.shift_ = shift
    return r


def same(a, b):
    return bool(np.array_equal(a.nav.to_numpy(), b.nav.to_numpy()) and len(a.trades) == len(b.trades))


def warn_split(r):
    """hook_warning_counts 依「少檔月執行日」與「其他」拆開（只對 C1 有意義）。"""
    o = {}
    fewt = FEW12_T[r.shift_]
    for w in r.hook_warnings:
        g = 'few' if w['t'] in fewt else 'other'
        o[f"{w['kind']}|{g}"] = o.get(f"{w['kind']}|{g}", 0) + 1
    return o


# ------------------------------------------------------------------ 驗收（只比陣列與計數，不印報酬）
acc = {}
base_main = T.run()
assert base_main.nav.index[0] == P.IDX[T0]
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
r = T.run(cost='x125'); BASE_VAR['v3_x125'] = r
acc['K0_v3_x125_between'] = bool(BASE_VAR['v3_x2'].nav.iloc[-1] < r.nav.iloc[-1] < base_main.nav.iloc[-1])
assert acc['K0_v3_x125_between'], '驗收 K0 ×1.25 期末不在嚴與 ×2 之間'
# sig_t 是訊號列
assert set(int(x) for x in base_main.trades_j['sig_t']) <= set(NTGT[0]), 'trades 的 sig_t 不是訊號列'
# K1 恆等掛勾
K1 = {}
for s in (0, 2):
    b0 = base_main if s == 0 else T.run(shift=s)
    for cfg in CELLS:
        r = run_cfg(cfg, shift=s, identity=True)
        K1[f'{cfg}|+{s}'] = same(r, b0); del r
    r = T.run(shift=s, entry=lambda c: c.order)
    K1[f'entry_identity|+{s}'] = same(r, b0); del r
    if s != 0:
        del b0
    gc.collect()
acc['K1'] = K1
assert all(K1.values()), f'驗收 K1 失敗 {K1}'
print('驗收 K0／K1 通過', json.dumps(acc, ensure_ascii=False), f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)

# ------------------------------------------------------------------ 指標
TV = dict(train=('2008-01', '2018-12'), valid=('2019-01', '2026-10'), p1=('2008-01', '2015-06'), p2=('2015-07', '2018-12'),
          full=('2008-01', '2026-10'), v1921=('2019-01', '2021-12'), v2226=('2022-01', '2026-10'))
STATK = ('n_buy', 'blk_limup', 'blk_lot', 'blk_min', 'blk_nocash', 'blk_cap', 'skip_cash', 'shrunk', 'noslot', 'blk_dropped', 'rb_up', 'rb_down', 'e50_orders')


def cagr_ex_year(nav, a, b, year):
    w = LB.window(nav, a, b)
    s = nav.loc[w['base']:w['end']]
    rr = s.pct_change().iloc[1:]
    rr = rr[rr.index.year != year]
    return float((1 + rr).prod() ** (245 / len(rr)) - 1)


def path_metrics(r):
    nav = r.nav
    o = {}
    for k, (a, b) in TV.items():
        w = LB.window(nav, a, b)
        o[k] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], calmar=w['calmar'], sharpe=w['sharpe'])
    o['full']['CAGR_cal'] = LB.window(nav, '2008-01', '2026-10')['CAGR_cal']
    o['valid']['CAGR_ex2020'] = cagr_ex_year(nav, '2019-01', '2026-10', 2020)
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    npy = r.daily['npos'].groupby(r.daily.index.year).mean()
    o['npos_year'] = {int(y): float(v) for y, v in npy.items()}
    return o


def weight(r):
    d = r.daily
    m = d['npos'] > 0
    return dict(avg_stockfrac=float(d['stockfrac'].mean()), avg_npos=float(d['npos'].mean()),
                avg_weight_per_stock=float((d['stockfrac'][m] / d['npos'][m]).mean()))


def pinfo(r):
    o = dict(n_trades=int(len(r.trades)), hook_warning_counts=dict(r.hook_warning_counts), final_nav=float(r.nav.iloc[-1]),
             stats={k: r.stats[k] for k in STATK if k in r.stats})
    if r.hook_warnings:
        o['hook_warning_split'] = warn_split(r)
    if isinstance(r.hinfo, dict) and all(isinstance(v, int) for v in r.hinfo.values()):
        o['hook_calls'] = dict(r.hinfo)
    return o


def summ(x):
    return dict(median=float(np.median(x)), min=float(x.min()), max=float(x.max()), n_pos=int((x > 1e-12).sum()), n_ge025=int((x >= 0.25).sum()))


# ------------------------------------------------------------------ K2 機制核對（只看筆數）
def k2_check(cfg, r, base_r):
    s = r.shift_
    o = {}
    lg = r.trades_j
    if cfg == 'C1_double':
        fewk12 = {t - 1 for t in FEW12_T[s]}
        m = lg['sig_t'].isin(fewk12)
        navv = r.nav.to_numpy()
        ratio = lg.loc[m, 'cost'].to_numpy() / navv[lg.loc[m, 'ent_t'].to_numpy() - 1 - T0] if m.any() else np.array([0.0])
        ratio_o = lg.loc[~m, 'cost'].to_numpy() / navv[lg.loc[~m, 'ent_t'].to_numpy() - 1 - T0]
        o = dict(n_buy_few=int(m.sum()), n_buy_other=int((~m).sum()), max_cost_frac_few=float(ratio.max()), median_cost_frac_few=float(np.median(ratio)),
                 max_cost_frac_other=float(ratio_o.max()), median_cost_frac_other=float(np.median(ratio_o)), hook_calls=dict(r.hinfo))
        o['ok'] = bool(o['max_cost_frac_few'] <= 0.145 and r.hinfo['few'] > 0)
    elif cfg == 'C2_skip':
        n_few_buys = int(lg['sig_t'].isin(FEWK[s]).sum())
        sb = {x['sig_date']: x['targets'] for x in base_r.signals}
        nonfew_same = all((x['targets'] == '') if len(sb[x['sig_date']].split()) <= FEW else (x['targets'] == sb[x['sig_date']]) for x in r.signals)
        o = dict(n_buys_in_few_months=n_few_buys, nonfew_signals_same=bool(nonfew_same), cleared=dict(r.hinfo))
        o['ok'] = bool(n_few_buys == 0 and nonfew_same)
    elif cfg == 'C3_fill3':
        sb = {x['sig_date']: x['targets'].split() for x in base_r.signals}
        n_add = 0; ok = True
        for x in r.signals:
            a = x['targets'].split(); b = sb[x['sig_date']]
            if len(b) <= FEW:
                ok &= set(b) <= set(a) and len(a) <= max(C3_FILL, len(b))
                n_add += len(a) - len(b)
            else:
                ok &= a == b
        o = dict(n_added=int(n_add), n_added_rec=int(sum(len(v) for v in r.hinfo.values())), structure_ok=bool(ok), few_months=len(r.hinfo))
        o['ok'] = bool(ok and n_add == o['n_added_rec'] and (s != 0 or n_add == 100))
    return o


# ------------------------------------------------------------------ 20 條路徑（主口徑＋三個敏感度口徑，完整協定）
VARIANTS = [('v3_strict', dict()), ('v3_x2', dict(cost='x2')), ('v3_x125', dict(cost='x125')), ('v2_strict', dict(version='v2'))]
PATHS = {v: {} for v, _ in VARIANTS}; NAVP = {}; MAINRES = {}; K2 = {}
for vname, vkw in VARIANTS:
    for cfg in CFGS:
        PATHS[vname][cfg] = {}
        for s in SHIFTS:
            base_s = None
            for cap in CAPS:
                if vname == 'v3_strict' and cfg == CUR and s == 0 and cap == 1e6:
                    r = base_main; r.hinfo = None; r.shift_ = 0
                else:
                    r = run_cfg(cfg, shift=s, capital=cap, **vkw)
                key = f'{int(cap / 1e4)}萬|+{s}'
                m = path_metrics(r); m.update(pinfo(r))
                PATHS[vname][cfg][key] = m
                if vname == 'v3_strict':
                    NAVP[f'{cfg}|{key}'] = r.nav.round(2)
                    if cfg != CUR and cap == 1e6:
                        if base_s is None:
                            base_s = base_main if s == 0 else T.run(shift=s)
                        K2[f'{cfg}|+{s}'] = k2_check(cfg, r, base_s)
                if vname == 'v3_strict' and s == 0 and cap == 1e6:
                    MAINRES[cfg] = r
                else:
                    del r
                gc.collect()
            if base_s is not None and base_s is not base_main:
                del base_s
        print('路徑', vname, cfg, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
acc['K2'] = K2
if not DRY:
    assert all(v['ok'] for v in K2.values()), f'驗收 K2 失敗 {K2}'
KEYS = list(PATHS['v3_strict'][CUR])


def pdiff(A, B, seg, met='CAGR'):
    return np.array([(A[p][seg][met] - B[p][seg][met]) * 100 for p in KEYS])


def bdiff(A, B, bear):
    return np.array([(A[p]['bears'][bear] - B[p]['bears'][bear]) * 100 for p in KEYS])


VB = ('2020上半', '2022', '2024-07～2025-04')


def protocol(PS):
    """PREREG 第五、六節（V3 除外）。PS＝{cfg: {路徑: metrics}}。"""
    med = lambda c, seg, met='CAGR': float(np.median([PS[c][p][seg][met] for p in KEYS]))
    SEL = dict(cur_train_median=med(CUR, 'train'), cur_train_dd_median=med(CUR, 'train', 'maxDD'), cands={})
    for cid, c in CANDS.items():
        d = pdiff(PS[c], PS[CUR], 'train')
        SEL['cands'][cid] = dict(cell=c, train_median=med(c, 'train'), train_dd_median=med(c, 'train', 'maxDD'),
                                 median_minus_cur_pp=(med(c, 'train') - SEL['cur_train_median']) * 100,
                                 dd_median_minus_cur_pp=(med(c, 'train', 'maxDD') - SEL['cur_train_dd_median']) * 100,
                                 paired_train=summ(d), paired_train_dd=summ(pdiff(PS[c], PS[CUR], 'train', 'maxDD')),
                                 paired_train_calmar_median=float(np.median(pdiff(PS[c], PS[CUR], 'train', 'calmar') / 100)),
                                 paired_train_bears={b: summ(bdiff(PS[c], PS[CUR], b)) for b in ('2008', '2011', '2015', '2018')},
                                 paired_p1=summ(pdiff(PS[c], PS[CUR], 'p1')), paired_p2=summ(pdiff(PS[c], PS[CUR], 'p2')))
    order = sorted(CANDS, key=lambda k: (-SEL['cands'][k]['train_median'], -SEL['cands'][k]['paired_train']['n_ge025'], list(CANDS).index(k)))
    TOP = order[0]; tc = SEL['cands'][TOP]
    SEL.update(order=order, top=TOP, top_cell=CANDS[TOP], cond_return_ge_cur_plus1=bool(tc['median_minus_cur_pp'] >= 1.0),
               cond_dd_not_deeper_than_cur_minus2=bool(tc['dd_median_minus_cur_pp'] >= -2.0))
    SEL['selected'] = TOP if (SEL['cond_return_ge_cur_plus1'] and SEL['cond_dd_not_deeper_than_cur_minus2']) else '不改'
    SEL['frozen'] = TOP; SEL['frozen_cell'] = CANDS[TOP]
    SEL['T0_paired_median_pp'] = tc['paired_train']['median']; SEL['T0_n_ge025'] = tc['paired_train']['n_ge025']
    SEL['T0_pass'] = bool(tc['paired_train']['median'] >= 1.0 and tc['paired_train']['n_ge025'] >= 14)
    VAL = {}
    for c in CELLS:
        dv = pdiff(PS[c], PS[CUR], 'valid')
        o = dict(paired_valid=summ(dv), paired_valid_dd=summ(pdiff(PS[c], PS[CUR], 'valid', 'maxDD')),
                 paired_valid_calmar=summ(pdiff(PS[c], PS[CUR], 'valid', 'calmar') / 100),
                 paired_v1921=summ(pdiff(PS[c], PS[CUR], 'v1921')), paired_v2226=summ(pdiff(PS[c], PS[CUR], 'v2226')),
                 paired_valid_ex2020=summ(pdiff(PS[c], PS[CUR], 'valid', 'CAGR_ex2020')),
                 paired_full=summ(pdiff(PS[c], PS[CUR], 'full')), paired_full_dd=summ(pdiff(PS[c], PS[CUR], 'full', 'maxDD')),
                 paired_bears={b: summ(bdiff(PS[c], PS[CUR], b)) for b in LB.BEARS})
        o['V1'] = bool(o['paired_valid']['n_pos'] >= 15)
        o['V2'] = bool(o['paired_valid']['median'] >= 2.0)
        o['V4'] = bool(all(o['paired_bears'][b]['median'] >= -2.0 for b in VB))
        bys = {}
        for s in SHIFTS:
            ks = [i for i, p in enumerate(KEYS) if p.endswith(f'+{s}')]
            bys[f'+{s}'] = dict(train=float(np.median(pdiff(PS[c], PS[CUR], 'train')[ks])), valid=float(np.median(dv[ks])),
                                full=float(np.median(pdiff(PS[c], PS[CUR], 'full')[ks])))
        o['by_shift_median_pp'] = bys
        VAL[c] = o
    return SEL, VAL


SEL, VAL = protocol(PATHS['v3_strict'])
TOP = SEL['top']; TOPC = SEL['frozen_cell']
print('訓練段選擇', SEL['selected'], '凍結', TOPC, 'T0', SEL['T0_pass'], flush=True)

# V3：兩邊最賺 5 筆聯集禁買
def top5_ban(r):
    lg = r.trades_j
    return lg[(lg['why'] != 'open_end') & (pd.to_datetime(lg['ent_date']) >= VALID0)].sort_values('pnl', ascending=False).head(5)


x_cur = top5_ban(MAINRES[CUR]); x_frz = top5_ban(MAINRES[TOPC])
BAN = {}
for x in (x_cur, x_frz):
    for y in x.itertuples():
        iv = (int(y.ent_t), int(y.exit_t))
        if iv not in BAN.setdefault(int(y.j), []):
            BAN[int(y.j)].append(iv)
fmt = lambda x: [dict(code=str(y.code), ent=str(pd.Timestamp(y.ent_date).date()), exit=str(pd.Timestamp(y.exit_date).date()), ret=float(y.ret), pnl=float(y.pnl)) for y in x.itertuples()]
ban_desc = dict(cur=fmt(x_cur), frozen=fmt(x_frz), union={str(P.COLS[j]): [[str(P.IDX[a].date()), str(P.IDX[b].date())] for a, b in v] for j, v in BAN.items()})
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
            V3P[c][f'{int(cap / 1e4)}萬|+{s}'] = dict(valid=dict(CAGR=LB.window(r.nav, '2019-01', '2026-10')['CAGR']), removed=cnt['removed'],
                                                      hook_warning_counts=dict(r.hook_warning_counts))
            del r; gc.collect()
assert K3['violations'] == 0, '驗收 K3 失敗'
acc['K3'] = K3
d3 = pdiff(V3P[TOPC], V3P[CUR], 'valid')
VAL[TOPC]['V3_paired_valid'] = summ(d3)
VAL[TOPC]['V3'] = bool(np.median(d3) > 0)
VAL[TOPC]['V3_ban'] = ban_desc
VAL[TOPC]['V3_cur_valid_median'] = float(np.median([V3P[CUR][p]['valid']['CAGR'] for p in KEYS]))
VAL[TOPC]['V3_frz_valid_median'] = float(np.median([V3P[TOPC][p]['valid']['CAGR'] for p in KEYS]))
print('V3 完成', f'{time.time()-t_start:.0f}s', flush=True)

fv = VAL[TOPC]
OVERALL = dict(selected=SEL['selected'], frozen_cell=TOPC, T0=SEL['T0_pass'], V1=fv['V1'], V2=fv['V2'], V3=fv['V3'], V4=fv['V4'])
OVERALL['pass_all'] = bool(SEL['selected'] != '不改' and all(OVERALL[k] for k in ('T0', 'V1', 'V2', 'V3', 'V4')))
OVERALL['verdict'] = (f'長期支持（{TOPC}）；仍不改 SURGE 正式規則，最多列為後續候選' if OVERALL['pass_all']
                      else '長期不支持，照現行（有幾檔買幾檔、每檔金額不變、其餘 0050）')
print('判定', json.dumps(OVERALL, ensure_ascii=False), flush=True)

# 敏感度口徑的完整協定（V3 不跑）
SENS = {}
for vname in ('v3_x2', 'v3_x125', 'v2_strict'):
    s_sel, s_val = protocol(PATHS[vname])
    tcs = s_sel['frozen_cell']
    SENS[vname] = dict(selection=s_sel, validation=s_val,
                       overall_exV3=dict(selected=s_sel['selected'], frozen_cell=tcs, T0=s_sel['T0_pass'], V1=s_val[tcs]['V1'], V2=s_val[tcs]['V2'], V4=s_val[tcs]['V4'],
                                         pass_exV3=bool(s_sel['selected'] != '不改' and s_sel['T0_pass'] and s_val[tcs]['V1'] and s_val[tcs]['V2'] and s_val[tcs]['V4'])))

# ------------------------------------------------------------------ 主跑 report（bench＝同口徑現行，規則 10）
REPORTS = {}; NAVM = {}; MAINSTATS = {}; NPOS_YEAR = {}
for vname, vkw in VARIANTS:
    bnav = BASE_VAR[vname].nav
    for cfg in CFGS:
        if vname == 'v3_strict':
            r = MAINRES[cfg]
        elif cfg == CUR:
            r = BASE_VAR[vname]; r.hinfo = None; r.shift_ = 0
        else:
            r = run_cfg(cfg, **vkw)
        REPORTS[f'{cfg}|{vname}'] = T.report(r, N_TRIALS, bench=bnav)
        NAVM[f'{cfg}|{vname}'] = r.nav.round(2)
        MAINSTATS[f'{cfg}|{vname}'] = dict(pinfo(r), weight=weight(r), meta={k: v for k, v in r.meta.items() if k not in ('runtime_s', 'maxrss_mb')})
        if vname == 'v3_strict':
            npy = r.daily['npos'].groupby(r.daily.index.year).mean()
            NPOS_YEAR[cfg] = {int(y): float(v) for y, v in npy.items()}
        elif cfg != CUR:
            del r
        gc.collect()
    print('主跑', vname, f'{time.time()-t_start:.0f}s', T.rss_mb(), 'MB', flush=True)
REP0050 = T.report(T.bench_nav(), N_TRIALS, bench=None)

# ------------------------------------------------------------------ 第 0 步描述（現行主跑）＋候選動到的交易
E50O = P.E50O


def trade_tab(lg, ntgt, mask=None):
    x = lg[lg['why'] != 'open_end'].copy()
    if mask is not None:
        x = x[mask.reindex(x.index).fillna(False).astype(bool)]
    if not len(x):
        return {}
    x['r50'] = E50O[x['exit_t'].to_numpy()] / E50O[x['ent_t'].to_numpy()] - 1
    x['ex'] = x['ret'] - x['r50']
    x['n_tgt'] = [ntgt.get(int(k), -1) for k in x['sig_t']]
    x['bk'] = np.where(x['n_tgt'] <= 2, '≤2', np.where(x['n_tgt'] <= 4, '3～4', '≥5'))
    ed = pd.to_datetime(x['ent_date'])
    per = dict(p1=(ed < '2015-07-01'), p2=(ed >= '2015-07-01') & (ed < '2019-01-01'), valid=(ed >= '2019-01-01'), full=ed.notna())
    out = {}
    for pn, pm in per.items():
        z = x[pm.to_numpy()]
        tot = float(z['pnl'].sum())
        o = {}
        for bk, zz in z.groupby('bk'):
            mm = zz.groupby('sig_t')['ex'].mean()
            o[bk] = dict(n=int(len(zz)), n_months=int(zz['sig_t'].nunique()), mean_ret=float(zz['ret'].mean()), median_ret=float(zz['ret'].median()),
                         win=float((zz['ret'] > 0).mean()), mean_r50=float(zz['r50'].mean()), mean_ex=float(zz['ex'].mean()), median_ex=float(zz['ex'].median()),
                         win_vs_0050=float((zz['ex'] > 0).mean()), month_mean_ex=float(mm.mean()),
                         month_t=float(mm.mean() / mm.std(ddof=1) * np.sqrt(len(mm))) if len(mm) > 1 and mm.std(ddof=1) > 0 else float('nan'),
                         pnl_sum=float(zz['pnl'].sum()), pnl_share=float(zz['pnl'].sum() / tot) if tot else float('nan'))
        out[pn] = o
    return out


STEP0 = dict(cur=trade_tab(MAINRES[CUR].trades_j, NTGT[0]))
lg1 = MAINRES['C1_double'].trades_j
STEP0['C1_doubled_trades'] = trade_tab(lg1, NTGT[0], lg1['sig_t'].isin({t - 1 for t in FEW12_T[0]}))
lg3 = MAINRES['C3_fill3'].trades_j
add3 = {(k, c) for k, v in (MAINRES['C3_fill3'].hinfo or {}).items() for c in v} if isinstance(MAINRES['C3_fill3'].hinfo, dict) else set()
STEP0['C3_added_trades'] = trade_tab(lg3, NTGT[0], pd.Series([(int(k), str(c)) in add3 for k, c in zip(lg3['sig_t'], lg3['code'])], index=lg3.index))
STEP0['C3_added_signals_shift0'] = {str(P.IDX[k].date()): v for k, v in (MAINRES['C3_fill3'].hinfo or {}).items() if v} if isinstance(MAINRES['C3_fill3'].hinfo, dict) else {}
STEP0['list_size'] = {f'+{s}': dict(n_months=len(NTGT[s]), n_le2=len(FEWK[s]), n_12=len(FEW12_T[s]), mean=float(np.mean(list(NTGT[s].values()))))
                      for s in SHIFTS}
print('第 0 步', f'{time.time()-t_start:.0f}s', flush=True)

# ------------------------------------------------------------------ 重新起跑（描述；凍結格與現行）
b50 = T.bench_nav()
d_pre = b50.index[b50.index < VALID0][-1]
FX = float(b50.loc[d_pre] / b50.iloc[0])
FRP = {CUR: {}, TOPC: {}}
for c in (CUR, TOPC):
    for s in SHIFTS:
        for cap in CAPS:
            if c == CUR:
                r = T.run(shift=s, capital=cap / FX, selector=fresh_wrap(None)); r.hinfo = None; r.shift_ = s
            else:
                r = run_cfg(c, shift=s, capital=cap / FX, fresh=True)
            pre_tr = int((pd.to_datetime(r.trades['ent_date']) < VALID0).sum()) if len(r.trades) else 0
            w = LB.window(r.nav, '2019-01', '2026-10')
            FRP[c][f'{int(cap / 1e4)}萬|+{s}'] = dict(valid=dict(CAGR=w['CAGR'], maxDD=w['maxDD']), nav_at_base=float(r.nav.loc[d_pre]),
                                                      trades_before_2019=pre_tr, hook_warning_counts=dict(r.hook_warning_counts))
            assert pre_tr == 0, '重新起跑：2019 前不該有個股交易'
            del r; gc.collect()
FRSUM = dict(factor=FX, base_date=str(d_pre.date()), valid=summ(pdiff(FRP[TOPC], FRP[CUR], 'valid')),
             valid_dd=summ(pdiff(FRP[TOPC], FRP[CUR], 'valid', 'maxDD')),
             cur_valid_median=float(np.median([FRP[CUR][p]['valid']['CAGR'] for p in KEYS])),
             frz_valid_median=float(np.median([FRP[TOPC][p]['valid']['CAGR'] for p in KEYS])))
print('重新起跑', f'{time.time()-t_start:.0f}s', flush=True)

# ------------------------------------------------------------------ 容量（1,000 萬，描述）
CAPA = {}
for c in CFGS:
    CAPA[c] = {}
    for s in SHIFTS:
        r = T.run(shift=s, capital=1e7) if c == CUR else run_cfg(c, shift=s, capital=1e7)
        st = r.stats
        CAPA[c][f'+{s}'] = dict(blk_cap=int(st['blk_cap']), n_buy=int(st['n_buy']), blk_min=int(st['blk_min']),
                                rate_approx=float(st['blk_cap'] / max(st['n_buy'] + st['blk_min'], 1)), hook_warning_counts=dict(r.hook_warning_counts))
        del r; gc.collect()
    CAPA[c]['mean_rate_approx'] = float(np.mean([CAPA[c][f'+{s}']['rate_approx'] for s in SHIFTS]))
print('容量', f'{time.time()-t_start:.0f}s', flush=True)

# ------------------------------------------------------------------ 20 條統計
PATHMED = {}
for vname in PATHS:
    PATHMED[vname] = {}
    for c in CFGS:
        PS = PATHS[vname][c]; o = {}
        for seg in TV:
            cg = [PS[p][seg]['CAGR'] for p in KEYS]; md = [PS[p][seg]['maxDD'] for p in KEYS]
            o[seg] = dict(CAGR_median=float(np.median(cg)), CAGR_min=float(min(cg)), CAGR_max=float(max(cg)),
                          maxDD_median=float(np.median(md)), maxDD_worst=float(min(md)), maxDD_best=float(max(md)))
        o['full']['CAGR_cal_median'] = float(np.median([PS[p]['full']['CAGR_cal'] for p in KEYS]))
        o['bears_median'] = {b: float(np.median([PS[p]['bears'][b] for p in KEYS])) for b in LB.BEARS}
        o['stats_total'] = {k: int(sum(PS[p]['stats'].get(k, 0) for p in KEYS)) for k in STATK}
        o['npos_year_median'] = {y: float(np.median([PS[p]['npos_year'][y] for p in KEYS])) for y in PS[KEYS[0]]['npos_year']}
        hw = {}; hs = {}
        for p in KEYS:
            for k, v in PS[p]['hook_warning_counts'].items():
                hw[k] = hw.get(k, 0) + int(v)
            for k, v in PS[p].get('hook_warning_split', {}).items():
                hs[k] = hs.get(k, 0) + int(v)
        o['hook_warning_total'] = hw; o['hook_warning_split_total'] = hs
        PATHMED[vname][c] = o
HOOKW_TOTAL = {}
def _add(d):
    for k, v in d.items():
        HOOKW_TOTAL[k] = HOOKW_TOTAL.get(k, 0) + int(v)
for vv in PATHS.values():
    for cc in vv.values():
        for m in cc.values():
            _add(m['hook_warning_counts'])
for blk in (V3P, FRP):
    for cc in blk.values():
        for m in cc.values():
            _add(m['hook_warning_counts'])
for m in MAINSTATS.values():
    _add(m['hook_warning_counts'])
for cc in CAPA.values():
    for k, m in cc.items():
        if isinstance(m, dict):
            _add(m['hook_warning_counts'])

S139 = json.loads((AG / 'long_base_v3' / 's139_on_v3.json').read_text())['tables']['v3|strict|A']

# ------------------------------------------------------------------ 輸出
pd.DataFrame(NAVM).to_csv(OUT / 'nav_main.csv.gz', index_label='date')
pd.DataFrame(NAVP).to_csv(OUT / 'nav_paths_v3.csv.gz', index_label='date')
res = dict(id='LONG-S67' + ('（乾跑）' if DRY else ''), dry=DRY, prereg_sha256=sha(HERE / 'PREREG.txt'), code_sha256=sha(Path(__file__)), n_trials=N_TRIALS,
           n_trials_note=f'{N_LEDGER}（trial_ledger 最後一列 LONG-S27）＋LONG-S46 預留 {N_RESERVE}＋本題 {N_CELLS} 格；總監依實際更正',
           cands=CANDS, current=CUR, params=dict(FEW=FEW, C1_MULT=C1_MULT, C1_CAP=C1_CAP, C3_LO=C3_LO, C3_HI=C3_HI, C3_FILL=C3_FILL, DEPTH=DEPTH),
           costs={k: T.COSTS[k] for k in ('strict', 'strict_x2', 'strict_x125')},
           acceptance=acc, selection=SEL, validation=VAL, overall=OVERALL, sensitivity_protocol=SENS,
           reports=REPORTS, report_0050=REP0050, s139_A_v3_quoted=S139, main_stats=MAINSTATS, npos_year_main=NPOS_YEAR, path_medians=PATHMED,
           step0=STEP0, fresh_restart_summary=FRSUM, capacity_1e7=CAPA, hook_warning_total=HOOKW_TOTAL,
           paths=PATHS, path_keys=KEYS, v3_paths=V3P, fresh_paths=FRP,
           engine_sha=T.SRC_SHA, tool_sha=dict(longtool=sha(AG / 'long_tool' / 'longtool.py'), longlib=sha(AG / 'long_base_v3' / 'longlib.py')),
           runtime_s=round(time.time() - t_start, 1), maxrss_mb=T.rss_mb())
(OUT / 'results.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
print('done', res['runtime_s'], 's', res['maxrss_mb'], 'MB')
