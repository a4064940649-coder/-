#!/usr/bin/env python3
"""S139 主程式：S135 凍結規則（A＝M|SOXMA_200|fut|1.0）與轉現金對照（C＝M|SOXMA_200|cash|1.0）套到 S75 v2 V_BRIDGE 2008～2026 連續帳戶。
直接 import ../s135_hedge_switch/s135lib.py 的 overlay2、tx_frame、build_signal（只讀）；基底＝本資料夾 build_base.py 產生的 base_daily*.csv.gz。
只跑一次：results.json 存在即拒跑；先核對 PREREG.sha256 與 PREREG 第九節的程式／資料 sha256。
用法：python3 -I -B run_s139.py"""
import sys, json, hashlib, re, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
TW = AG.parent
sys.path.insert(0, str(AG / 's135_hedge_switch'))
import s135lib as S5                                            # noqa: E402
L4 = S5.L4
assert not (HERE / 'results.json').exists(), 'results.json 已存在：只跑一次'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
pre = (HERE / 'PREREG.txt')
assert (HERE / 'PREREG.sha256').read_text().split()[0] == sha(pre), 'PREREG 被改過'
for line in pre.read_text().splitlines():
    m = re.match(r'^(code|data|ref )\s*(\S+) ([0-9a-f]{64})$', line)
    if m:
        p = m.group(2)
        f = (TW / p) if p.startswith('raw/') else (HERE / p)
        assert sha(f) == m.group(3), f'sha 不符 {p}'
t0 = time.time()
N_TRIALS, SRV = 4189 + 2, 0.25
END = '2026-10-22'
SEG = {'P1_2008-01～2015-06（全新樣本外）': ('2008-01-03', '2015-06-30'), 'P2_2015-07～2021-12（原訓練期）': ('2015-07-01', '2021-12-31'),
       'P3_2022-01～2026-10（原驗證期）': ('2022-01-01', END), 'FULL_2008～2026': ('2008-01-03', END)}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


def met(r):
    m = L4.metrics(r)
    m['dsr'] = L4.dsr(m['sharpe'], m['n_days'], N_TRIALS, m['skew'], m['kurt'], SRV)
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in m.items()}


def seg_mdd(r, a, b):
    s = r.loc[a:b].dropna(); eq = (1 + s).cumprod(); eq = pd.concat([pd.Series([1.0], index=[s.index[0] - pd.Timedelta(days=1)]), eq])
    # 段內峰到谷：以段內第一天收盤為起點（同 S75 bear_block：nav.loc[a:b]），所以去掉人工起點
    eq = eq.iloc[1:]
    dd = eq / eq.cummax() - 1
    tr = dd.idxmin(); pk = eq.loc[:tr].idxmax()
    return dict(mdd=round(float(dd.min()), 6), peak=str(pk.date()), trough=str(tr.date()))


def yearly(r):
    return {int(y): round(float((1 + g).prod() - 1), 6) for y, g in r.groupby(r.index.year)}


bases = {'strict': S5.pd.read_csv(HERE / 'base_daily.csv.gz', parse_dates=['date']).set_index('date'),
         'x2': pd.read_csv(HERE / 'base_daily_x2.csv.gz', parse_dates=['date']).set_index('date')}
idx = bases['strict'].index
assert bases['x2'].index.equals(idx)
tx = S5.tx_frame(idx)
risk = S5.build_signal('SOXMA_200', idx)
assert risk.loc['2008-01-03':].notna().all()
e50 = bases['strict']['e50C'].pct_change().loc['2008-01-03':]
res = dict(prereg_sha=sha(pre), n_trials=N_TRIALS, sr_var_ann=SRV, tx_open_fill_days=int(tx['open_fill'].sum()),
           tx_missing_held_days=int(tx['held'].isna().sum()), runs={}, seg={}, yearly={}, bears={}, restart={}, oos_events={})
RET = {}
for bk, cm in (('strict', 1.0), ('x2', 2.0)):
    b = bases[bk]
    r0 = b['navC'].pct_change().loc['2008-01-03':]
    RET[(bk, 'orig')] = r0
    for cell, dest in (('A', 'fut'), ('C', 'cash')):
        o = S5.overlay2(b, tx, risk, dest, 'M', 1.0, '2008-01-03', END, cost_mult=cm)
        assert o['ret'].index.equals(r0.index)
        RET[(bk, cell)] = o['ret']
        o1 = S5.overlay2(b, tx, risk, dest, 'M', 1.0, '2008-01-03', '2015-06-30', cost_mult=cm)    # 因果模擬：截到 P1 末＝同一條路徑的 P1 部分
        assert np.allclose(o1['ret'].values, o['ret'].loc[:'2015-06-30'].values, rtol=0, atol=1e-13)
        res['runs'][f'{bk}|{cell}'] = dict(full=dict(n_switch=o['n_switch'], cost_sum=o['cost_sum'], risk_frac=o['risk_frac'], mean_hedge=o['mean_hedge'], minC=o['minC']),
                                           P1=dict(n_switch=o1['n_switch'], cost_sum=o1['cost_sum'], risk_frac=o1['risk_frac'], mean_hedge=o1['mean_hedge'], minC=o1['minC']))
        if bk == 'strict':
            RET[('hedge', cell)] = o['hedge']
RET[('strict', '0050')] = e50
for bk in ('strict', 'x2'):
    res['seg'][bk] = {}
    for sk, (a, z) in SEG.items():
        res['seg'][bk][sk] = {c: met(RET[(bk, c)].loc[a:z]) for c in ('orig', 'A', 'C')}
        if bk == 'strict':
            res['seg'][bk][sk]['0050'] = met(e50.loc[a:z])
    res['yearly'][bk] = {c: yearly(RET[(bk, c)]) for c in ('orig', 'A', 'C')}
res['yearly']['strict']['0050'] = yearly(e50)
res['bears'] = {k: {c: seg_mdd(RET[('strict', c)], a, z) for c in ('orig', 'A', 'C', '0050')} for k, (a, z) in BEARS.items()}


# ---------------- 判定（P1，A 對原版，嚴成本主結果）
def judge(sk, bk='strict', cell='A'):
    o, a = res['seg'][bk][sk]['orig'], res['seg'][bk][sk][cell]
    k1 = (a['maxDD'] - o['maxDD']) * 100 >= 5.0
    k2 = (a['CAGR'] - o['CAGR']) * 100 >= -3.0
    k3 = a['calmar'] > o['calmar']
    return dict(mdd_shallower_pp=round((a['maxDD'] - o['maxDD']) * 100, 3), cagr_diff_pp=round((a['CAGR'] - o['CAGR']) * 100, 3),
                calmar=(o['calmar'], a['calmar']), K1=bool(k1), K2=bool(k2), K3=bool(k3), all=bool(k1 and k2 and k3))


P1 = list(SEG)[0]; FULL = list(SEG)[3]
res['judge'] = dict(main_P1_A=judge(P1), full_A=judge(FULL), P1_C=judge(P1, cell='C'), full_C=judge(FULL, cell='C'),
                    P1_A_cost_x2=judge(P1, 'x2'), full_A_cost_x2=judge(FULL, 'x2'))
for sk in SEG:
    res['judge'][f'{sk}|A'] = judge(sk)
    res['judge'][f'{sk}|C'] = judge(sk, cell='C')

# ---------------- 對帳：V_BRIDGE 基底上照 S135 方式重新起跑
b = bases['strict']
REF = {'train': dict(win=('2015-07-02', '2021-12-31'), S135_orig=(0.2744, -0.2700), S135_A=(0.27039501632635154, -0.22840373107346523), S135_C=(0.24821945085643993, -0.22977812122190755)),
       'valid': dict(win=('2022-01-01', '2026-10-31'), S135_orig=(0.45156320562071084, -0.3160938701140008), S135_A=(0.4867155614954055, -0.2503933731266982), S135_C=None)}
for k, v in REF.items():
    a, z = v['win']
    r0 = b['navC'].pct_change().loc[a:z]
    oa = S5.overlay2(b, tx, risk, 'fut', 'M', 1.0, a, z); oc = S5.overlay2(b, tx, risk, 'cash', 'M', 1.0, a, z)
    ma, mc, m0 = met(oa['ret']), met(oc['ret']), met(r0.loc[oa['ret'].index[0]:])
    mcont = met(RET[('strict', 'A')].loc[a:z])
    res['restart'][k] = dict(window=[str(oa['ret'].index[0].date()), str(oa['ret'].index[-1].date())], VB_orig=m0, VB_A_restart=ma, VB_C_restart=mc, VB_A_continuous=mcont,
                             VB_A_minC=oa['minC'], VB_A_n_switch=oa['n_switch'], S135=dict(orig=v['S135_orig'], A=v['S135_A'], C=v['S135_C']),
                             diff_pp=dict(orig_cagr=round((m0['CAGR'] - v['S135_orig'][0]) * 100, 2), orig_mdd=round((m0['maxDD'] - v['S135_orig'][1]) * 100, 2),
                                          A_cagr=round((ma['CAGR'] - v['S135_A'][0]) * 100, 2), A_mdd=round((ma['maxDD'] - v['S135_A'][1]) * 100, 2),
                                          A_minus_orig_cagr_VB=round((ma['CAGR'] - m0['CAGR']) * 100, 2), A_minus_orig_cagr_S135=round((v['S135_A'][0] - v['S135_orig'][0]) * 100, 2),
                                          A_minus_orig_mdd_VB=round((ma['maxDD'] - m0['maxDD']) * 100, 2), A_minus_orig_mdd_S135=round((v['S135_A'][1] - v['S135_orig'][1]) * 100, 2)))

# ---------------- 樣本外事件（P1）
ex = b['exec_day'].values.astype(bool); rk = risk.reindex(idx).fillna(0).values > 0.5; sf = b['stockfrac'].fillna(0).values
i_start = int(idx.searchsorted(pd.Timestamp('2008-01-03'))); i_p1end = int(idx.searchsorted(pd.Timestamp('2015-06-30'), side='right')) - 1
dec = [i for i in range(i_start, len(idx)) if ex[i] or i == i_start]
rows = [dict(i=i, date=str(idx[i].date()), risk=bool(rk[i]), sf_prev=float(sf[i - 1])) for i in dec]
events = []; cur = None
for j, d in enumerate(rows):
    if d['risk'] and cur is None:
        cur = dict(start_i=d['i'], decisions=[])
    if cur is not None:
        if d['risk']:
            cur['decisions'].append((d['date'], round(d['sf_prev'], 4)))
        else:
            cur['end_i'] = d['i'] - 1; events.append(cur); cur = None
if cur is not None:
    cur['end_i'] = len(idx) - 1; events.append(cur)
rA, r0s, rC = RET[('strict', 'A')], RET[('strict', 'orig')], RET[('strict', 'C')]
EV = []
for e in events:
    a, z = idx[e['start_i']], idx[e['end_i']]
    ga = float((1 + rA.loc[a:z]).prod()); g0 = float((1 + r0s.loc[a:z]).prod()); gc = float((1 + rC.loc[a:z]).prod())
    EV.append(dict(start=str(a.date()), end=str(z.date()), n_risk_decisions=len(e['decisions']), decisions=e['decisions'],
                   orig_ret=round(g0 - 1, 5), A_ret=round(ga - 1, 5), C_ret=round(gc - 1, 5),
                   A_hedge_pnl_rel=round(ga / g0 - 1, 5), C_rel=round(gc / g0 - 1, 5),
                   twii_proxy_e50_ret=round(float((1 + e50.loc[a:z]).prod() - 1), 5), in_P1=bool(e['start_i'] <= i_p1end)))
res['oos_events'] = dict(n_decisions_P1=sum(1 for d in rows if d['i'] <= i_p1end), n_risk_decisions_P1=sum(1 for d in rows if d['i'] <= i_p1end and d['risk']),
                         n_risk_decisions_all=sum(1 for d in rows if d['risk']), events=EV)
p1ev = [e for e in EV if e['in_P1']]
if p1ev:
    best = max(p1ev, key=lambda e: e['A_hedge_pnl_rel'])
    rr = rA.loc[:'2015-06-30'].copy(); rr.loc[best['start']:best['end']] = r0s.loc[best['start']:best['end']]
    srt = sorted(p1ev, key=lambda e: -e['A_hedge_pnl_rel'])
    rr2 = rA.loc[:'2015-06-30'].copy()
    for e in srt[:2]:
        rr2.loc[e['start']:e['end']] = r0s.loc[e['start']:e['end']]
    res['oos_events']['drop_best'] = dict(event=[best['start'], best['end']], P1_A_without=met(rr), P1_orig=res['seg']['strict'][P1]['orig'])
    res['oos_events']['drop_best2'] = dict(events=[[e['start'], e['end']] for e in srt[:2]], P1_A_without=met(rr2))
    res['oos_events']['sum_rel_pos'] = round(sum(e['A_hedge_pnl_rel'] for e in p1ev if e['A_hedge_pnl_rel'] > 0), 5)
    res['oos_events']['sum_rel_neg'] = round(sum(e['A_hedge_pnl_rel'] for e in p1ev if e['A_hedge_pnl_rel'] < 0), 5)
# 風險高時的平均避險比例（空單名目占總資產）
h = RET[('hedge', 'A')]
res['hedge_ratio_when_hedged'] = {sk: float(h.loc[a:z][h.loc[a:z] > 0].mean()) if (h.loc[a:z] > 0).any() else 0.0 for sk, (a, z) in SEG.items()}
res['hedged_day_frac'] = {sk: float((h.loc[a:z] > 0).mean()) for sk, (a, z) in SEG.items()}
res['runtime_s'] = round(time.time() - t0, 1)
navs = pd.DataFrame({'orig': (1 + RET[('strict', 'orig')]).cumprod() * 1e6, 'A_fut': (1 + rA).cumprod() * 1e6, 'C_cash': (1 + rC).cumprod() * 1e6,
                     'e0050': (1 + e50).cumprod() * 1e6, 'A_short_notional_frac': h})
navs.index.name = 'date'
navs.round(6).to_csv(HERE / 'nav_s139.csv.gz')
json.dump(res, open(HERE / 'results.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res['judge'], ensure_ascii=False))
for bk in ('strict', 'x2'):
    for sk in SEG:
        print(bk, sk, {c: (round(v['CAGR'] * 100, 2), round(v['maxDD'] * 100, 2), round(v['sharpe'], 3), round(v['calmar'], 3), round(v['dsr'], 3)) for c, v in res['seg'][bk][sk].items()})
print('bears', {k: {c: round(x['mdd'] * 100, 2) for c, x in v.items()} for k, v in res['bears'].items()})
print('restart', json.dumps(res['restart'], ensure_ascii=False)[:3000])
print('events', json.dumps(res['oos_events'], ensure_ascii=False))
print('runs', json.dumps(res['runs'], ensure_ascii=False))
print(res['runtime_s'], 's')
