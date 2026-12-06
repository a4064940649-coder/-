#!/usr/bin/env python3
"""MON-07b 複查：用第一輪 mon_tests.py 的反例檢查錯 1～5 是否修好，另檢查 ctx.u、hook_warnings、factory。
python3 -I -B mon_tests_b.py → mon_tests_b.json（只寫 monitor/ 內）。"""
import sys, json, time
from pathlib import Path
import numpy as np, pandas as pd

OUTD = Path(__file__).resolve().parent
sys.path.insert(0, str(OUTD.parent))
import longtool as T  # noqa: E402

OUT = {}; t_start = time.time()


def same(a, b):
    n = np.array_equal(a.nav.to_numpy(), b.nav.to_numpy())
    d = all(np.array_equal(a.daily[c].to_numpy(float), b.daily[c].to_numpy(float), equal_nan=True) for c in ('navO', 'stockfrac', 'B', 'npos'))
    tr = a.trades.shape == b.trades.shape and all((a.trades[c].astype(str).to_numpy() == b.trades[c].astype(str).to_numpy()).all() for c in a.trades.columns if c != 'score')
    return bool(n and d and tr)


def cg(nav):
    return float(T.K.cagr(nav, nav.index[0], nav.index[-1]))


def err(fn):
    try:
        r = fn()
        return dict(error=None, n_buy=r.stats['n_buy'], final=float(r.nav.iloc[-1]))
    except Exception as e:
        return dict(error=f'{type(e).__name__}: {str(e)[:160]}')


P, U = T.panel()
base = T.run()
ref_pub = pd.read_csv(T.V3 / 'nav_2008_2026_v3.csv.gz', index_col=0, parse_dates=True)['V_BRIDGE']
OUT['base'] = dict(final=float(base.nav.iloc[-1]), cagr_cal=cg(base.nav), vs_published_maxabs_rounded2=float((base.nav.round(2) - ref_pub).abs().max()),
                   engine_sha=base.meta['engine_sha'], hook_warnings_attr=hasattr(base, 'hook_warnings'))
cut2 = int(np.searchsorted(P.IDX.values, np.datetime64('2015-01-05')))

# 錯 2：entry 回傳已持有／重複
OUT['err2_entry'] = dict(add_held=err(lambda: T.run(entry=lambda c: list(c.order) + [j for j in c.pos if j not in c.order])),
                         duplicate_first=err(lambda: T.run(entry=lambda c: list(c.order) + list(c.order[:1]))),
                         reverse_ok=err(lambda: T.run(entry=lambda c: list(c.order)[::-1])),
                         tuple_ok=err(lambda: T.run(entry=lambda c: tuple(c.order))),
                         numpy_ok=err(lambda: T.run(entry=lambda c: np.array(c.order, dtype=np.int64))))
# 錯 3：size
OUT['err3_size'] = dict(nan=err(lambda: T.run(size=lambda c: float('nan'))), negative=err(lambda: T.run(size=lambda c: -1e6)),
                        inf=err(lambda: T.run(size=lambda c: float('inf'))), none=err(lambda: T.run(size=lambda c: None)),
                        numpy_float_ok=err(lambda: T.run(size=lambda c: np.float64(c.u))))
r = T.run(size=lambda c: 1e12)
OUT['err3_size']['huge'] = dict(n_buy=r.stats['n_buy'], warning_counts=r.hook_warning_counts, blk_min=r.stats['blk_min'], first_warning=(r.hook_warnings[0] if r.hook_warnings else None))
r = T.run(size=lambda c: c.u)
OUT['err3_size']['identity'] = dict(same_as_base=same(r, base), warning_counts=r.hook_warning_counts, engine_blk_min=r.stats['blk_min'], engine_shrunk=r.stats['shrunk'])
# 為什麼 identity 沒有 size_over_avail？確認原版縮量次數
OUT['err3_size']['identity']['base_shrunk'] = base.stats['shrunk']

# 錯 1：前視探針（同第一輪 T4／T4b）
REC = dict(acc={}, close={}, buy=[])


def acc_rec(c):
    REC['acc'][c.t] = (c.v50, c.B, float(c.navO_today))
    return None


def ex_rec(c):
    REC['close'][c.t] = (c.v50, c.B)
    return False


def sz_rec(c):
    REC['buy'].append((c.t, c.cash, c.v50, c.B, c.eq, c.sv, c.u))
    return c.u


r = T.run(account=acc_rec, exit=ex_rec, size=sz_rec)
rows = []
for t, (v50a, Ba, nO) in REC['acc'].items():
    if t - 1 in REC['close'] and REC['close'][t - 1][0] > 1e3:
        v50c, Bc = REC['close'][t - 1]
        rows.append((t, v50a / v50c, Ba / Bc if Bc > 0 else 1.0, P.E50[t] / P.E50[t - 1], np.isnan(nO)))
df = pd.DataFrame(rows, columns=['t', 'rv', 'rB', 'close_ret', 'nO_nan'])
pre = df[df['t'] < cut2]; post = df[df['t'] >= cut2]
bu = pd.DataFrame(REC['buy'], columns=['t', 'cash', 'v50', 'B', 'eq', 'sv', 'u'])
bpre = bu[bu['t'] < cut2]; bpost = bu[bu['t'] >= cut2]
OUT['err1_lookahead'] = dict(
    result_same_as_base=same(r, base),
    pre_n=int(len(pre)), pre_v50_ratio_max_abs_dev_from_1=float((pre['rv'] - 1).abs().max()), pre_B_ratio_max_abs_dev_from_1=float((pre['rB'] - 1).abs().max()),
    pre_days_ratio_equals_today_close_ret_and_ret_nonzero=int(((pre['rv'] - pre['close_ret']).abs().lt(1e-12) & (pre['close_ret'] - 1).abs().gt(1e-12)).sum()),
    post_v50_ratio_max_abs_dev_from_1=float((post['rv'] - 1).abs().max()),
    navO_nan_pre_share=float(pre['nO_nan'].mean()), navO_nan_post_share=float(post['nO_nan'].mean()),
    buy_pre_n=int(len(bpre)), buy_pre_all_nan=bool(bpre[['cash', 'v50', 'B', 'eq', 'sv']].isna().all().all()), buy_pre_u_finite=bool(np.isfinite(bpre['u']).all()),
    buy_post_finite=bool(np.isfinite(bpost[['cash', 'v50', 'B', 'eq', 'sv']].to_numpy()).all()))
# T4b 偷看規則重跑
PREV = {}


def acc_cheat(c):
    if c.t < cut2 and c.t - 1 in PREV and PREV[c.t - 1] > 1e3 and c.v50 > 1e3 and c.v50 / PREV[c.t - 1] - 1 < -0.015 and c.pos:
        return {'flag': 'all', 'why': 'peek'}
    return None


def ex_prev(c):
    PREV[c.t] = c.v50
    return False


r = T.run(account=acc_cheat, exit=ex_prev)
OUT['err1_peek_exploit'] = dict(n_peek_sells=int((r.trades['why'] == 'peek').sum()), same_as_base=same(r, base))

# ctx.u 在 2015 前能不能還原出今天 0050 收盤（評估第 3 點）：同一執行日連續兩筆買進之間，u 不變；跨執行日 u 的變化混了個股與 0050
# 量化：用 u×div＝sv＝eq−B，eq 裡 0050 部位 ≈ v50。估「u 隱含的今天 0050 收盤資訊」上限：v50 佔 eq 的比例
v50share = []
for t, (v50a, Ba, nO) in REC['acc'].items():
    if t < cut2 and t in set(bpre['t']):
        pass
exec_pre = sorted(set(bpre['t']))
OUT['u_eval'] = dict(n_exec_days_pre=len(exec_pre), n_size_calls_pre=int(len(bpre)),
                     note='2015-01-05 前每月執行日一次；u＝(eq−B)/div，eq 含 0050 部位×今天收盤／前收。研究員若拿 u 跨日比較可間接得到今天 0050 收盤資訊。')
# 量化：2015 前執行日，u 用「今天收盤」與用「前一天收盤」估 0050 部位的差距（相對 u）
diffs = []
for t in exec_pre:
    if t - 1 in REC['close']:
        v50c, Bc = REC['close'][t - 1]
        rr = P.E50[t] / P.E50[t - 1]
        u0 = bpre[bpre['t'] == t]['u'].iloc[0]
        # eq 中 0050 部位（含 B 的部分）多乘了 rr；sv＝eq−B，B 也乘 rr → sv 中 0050 影響＝(v50c−Bc)×(rr−1)
        diffs.append(abs((v50c - Bc) * (rr - 1) / 10.0) / u0)
OUT['u_eval']['rel_effect_on_u_median'] = float(np.median(diffs)) if diffs else None
OUT['u_eval']['rel_effect_on_u_max'] = float(np.max(diffs)) if diffs else None

# 錯 4：report bench='base'
NT = 4249
OUT['err4_report'] = {}
for name, kw in (('MASK', dict(rule='MASK')), ('shift2', dict(shift=2)), ('div8', dict(div=8)), ('v2_x2', dict(version='v2', cost='x2'))):
    rr_ = T.run(**kw)
    rep = T.report(rr_, n_trials=NT)
    OUT['err4_report'][name] = float(rep['vs_bench']['seg']['全期']['CAGR_pp'])
try:
    T.report(base.nav, n_trials=NT); OUT['err4_report']['series_base'] = 'no error'
except ValueError as e:
    OUT['err4_report']['series_base'] = f'ValueError: {str(e)[:80]}'

# 錯 5：有狀態掛勾＋factory
def make_dd(lo=-0.25, hi=-0.10):
    st = dict(on=False)

    def f(c):
        h = c.nav_hist; dd = h[-1] / h.max() - 1
        if not st['on'] and dd < lo:
            st['on'] = True
        elif st['on'] and dd > hi:
            st['on'] = False; return {'idle': 'e50'}
        return {'flag': 'all', 'why': 'dd', 'block_buys': True, 'idle': 'cash'} if st['on'] else None
    return f


# 故意做一個「跑完狀態停在 on」的情況：只跑到 2009 年就會在回撤中 → 用 lo=-0.05、hi=+1（永不恢復）
h = make_dd(-0.05, 1.0)
a1 = T.run(account=h); a2 = T.run(account=h)
f1 = T.run(account=make_dd(-0.05, 1.0)); f2 = T.run(account=make_dd(-0.05, 1.0))
p20 = T.paths20(factory=lambda: dict(account=make_dd(-0.05, 1.0)))
one = T.run(shift=1, capital=8e5, account=make_dd(-0.05, 1.0))
try:
    T.paths20(factory=lambda: dict(account=make_dd()), account=make_dd()); fdup = 'no error'
except AssertionError as e:
    fdup = f'AssertionError: {e}'
OUT['err5_state'] = dict(reused_instance_run_twice_same=same(a1, a2), reused_first_final=float(a1.nav.iloc[-1]), reused_second_final=float(a2.nav.iloc[-1]),
                         factory_twice_same=same(f1, f2), paths20_factory_path_80萬_shift1_matches_fresh=abs(p20['paths']['80萬|+1']['cagr_full'] - cg(one.nav)) < 1e-15,
                         factory_dup_key=fdup)

# 狀態殘留
again = T.run()
OUT['residue'] = dict(base_after_all_same=same(again, base), maxrss_mb=T.rss_mb())
OUT['runtime_s'] = round(time.time() - t_start, 1)
(OUTD / 'mon_tests_b.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1, default=str))
for k, v in OUT.items():
    print(k, json.dumps(v, ensure_ascii=False, default=str)[:900])
