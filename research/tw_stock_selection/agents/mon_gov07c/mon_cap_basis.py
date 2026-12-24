#!/usr/bin/env python3
"""MON 全期容量抽核第二部分：引擎重算＋「實買金額」口徑敏感度（D-399）。寫於執行之前。
對象 36 格 × 20 條。含成本口徑＝成交紀錄的 cost（股數×(開盤價＋滑價)＋手續費）；不含成本口徑＝股數×原始開盤價。目標金額兩口徑相同。
比對：(1) 含成本口徑對 CAPCHECK_FULL.json 的 #3（全期、五段）、#4（全期）、#6（全期）逐位相同；
      (2) 截到 2018-12-28 對 r2008_redo/CAPCHECK.json 的 #3 全段；
      (3) 不含成本口徑下，#3 旗標、兩時代單獨看的旗標有沒有改變。#4、#9 不用金額，只驗證「買到與否」在兩口徑相同。
不輸出、不印任何報酬、淨值、代號、名單；不呼叫 full.py、不寫 agents/r2008_full。輸出：mon_cap_basis_result.json（本資料夾）。
用法：nice -n 19 python3 -I -B mon_cap_basis.py"""
import sys, json, gc, time
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; AG = H.parent
OUT = H / 'mon_cap_basis_result.json'
assert not OUT.exists(), '結果檔已存在'
sys.path.insert(0, str(AG / 'r2008_full'))
import fulllib as F
R = F.R
F.check_r2008_lock(); R.set_div('U1'); T = R.engine(); F.check_odd_engine()          # check_deps 會把本稽核程式自己當成未登記模組而拒絕；改在執行前以 sha256sum -c DEPS.sha256 核（全部相符）
P, U = T.panel(); IDX = P.IDX
assert IDX[P.t0] == F.START and IDX[-1] == F.END
Z, _ = R.scores(P, 'B2'); del _; gc.collect()
FULL = json.loads((AG / 'r2008_full' / 'CAPCHECK_FULL.json').read_text())['cells']
DEV = json.loads((AG / 'r2008_redo' / 'CAPCHECK.json').read_text())['cells']
ODD = pd.Timestamp('2020-10-26'); DEVEND = pd.Timestamp('2018-12-28')
SEGS = {'pre_2020_10_26': lambda d: d < ODD, 'from_2020_10_26': lambda d: d >= ODD,
        'y2008_2012': lambda d: d.year <= 2012, 'y2013_2018': lambda d: (d.year >= 2013) & (d.year <= 2018), 'y2019_2026': lambda d: d.year >= 2019}


def st3(x):
    x = np.asarray(x, float)
    return dict(median=float(np.median(x)), min=float(x.min()), share_ge60=float((x >= 0.6).mean()), n_days=int(len(x)))


ok3 = lambda s: bool(s['median'] >= 0.6 and s['share_ge60'] >= 2 / 3)
near = lambda s: dict(median=s['median'], days_over=float(round(s['share_ge60'] * s['n_days']) - s['n_days'] * 2 / 3))
Q3 = ('all', 'pre_2020_10_26', 'from_2020_10_26')


def part(b, amt, th):
    return float(b[b > th * amt].sum() / b.sum())


res = dict(cells={}, mismatch_full=[], mismatch_dev=[], cost_over_raw_min=9.0, cost_over_raw_max=0.0)
t0 = time.time(); cmp_full = cmp_dev = 0
for cell in R.CELLS:
    res['cells'][cell] = dict(gid=R.GID[cell], paths={})
    for cap, s in R.PATHS:
        rec = []

        def size(ctx):
            if R.cap_category(P, int(ctx.t), int(ctx.j), ctx.free) is None:
                rec.append((int(ctx.t), int(ctx.j), float(ctx.u)))
            return ctx.u

        r = R.run_cell(T, P, U, Z, cell, cap, s, hooks=dict(size=size)); lg = r.lg
        inc, exc = {}, {}
        for t, j, c, sh in zip(lg['ent_t'].astype(int), lg['j'].astype(int), lg['cost'].astype(float), lg['shares'].astype(float)):
            raw = sh * float(P.O[t, j]); inc[(t, j)] = inc.get((t, j), 0.0) + c; exc[(t, j)] = exc.get((t, j), 0.0) + raw
            q = c / raw - 1; res['cost_over_raw_min'] = min(res['cost_over_raw_min'], q); res['cost_over_raw_max'] = max(res['cost_over_raw_max'], q)
        w = pd.DataFrame(rec, columns=['t', 'j', 'u']); w = w[w['t'] <= P.T - 1]
        w['i'] = [inc.get(q, 0.0) for q in zip(w['t'], w['j'])]; w['e'] = [exc.get(q, 0.0) for q in zip(w['t'], w['j'])]
        assert ((w['i'] > 0) == (w['e'] > 0)).all()                       # 買到與否兩口徑相同 → #4 不變
        g = w.groupby('t'); su = g['u'].sum(); su = su[su > 0]
        ri, re_ = g['i'].sum().loc[su.index] / su, g['e'].sum().loc[su.index] / su
        d = IDX[su.index.to_numpy()]
        k = R.pkey(cap, s); J = FULL[cell]['paths'][k]; a = {}
        for nm, x in (('inc', ri), ('exc', re_)):
            x = x.to_numpy(); a[nm] = {'all': st3(x)}; a[nm].update({q: st3(x[np.asarray(f(d))]) for q, f in SEGS.items()})
        for q, y in [('all', J['#3_fill_ratio'])] + [(q, J['#3_by_segment'][q]) for q in SEGS]:
            for z in ('median', 'min', 'share_ge60', 'n_days'):
                cmp_full += 1
                if a['inc'][q][z] != y[z]:
                    res['mismatch_full'].append([cell, k, '#3', q, z, a['inc'][q][z], y[z]])
        nf = w[w['i'] == 0].groupby('t').size().to_dict(); hr = R.held_ratios(P, lg, r.S2['info'], nf); hv = [hr[t] for t in sorted(hr)]
        hp = R.hold_pass([v[0] for v in hv], [v[1] for v in hv])
        A4, B4 = J['#4_held_over_nominal'], J['#4b_in_list']
        for z, y in (('median_A', A4['median']), ('min_A', A4['min']), ('median_B', B4['median']), ('min_B', B4['min'])):
            cmp_full += 1
            if hp[z] != y:
                res['mismatch_full'].append([cell, k, '#4', 'all', z, hp[z], y])
        b = w[w['i'] > 0]; am = P.AMT[b['t'].to_numpy(), b['j'].to_numpy()]
        p6 = {nm: [part(b[c].to_numpy(), am, th) for th in (0.01, 0.0034)] for nm, c in (('inc', 'i'), ('exc', 'e'))}
        for v, z in zip(p6['inc'], ('share_amt_over_1pct', 'share_amt_over_0_34pct')):
            cmp_full += 1; y = J['#6_participation']['all'][z]
            if v != y:
                res['mismatch_full'].append([cell, k, '#6', 'all', z, v, y])
        m = np.asarray(d <= DEVEND); dv = {nm: st3(x.to_numpy()[m]) for nm, x in (('inc', ri), ('exc', re_))}
        y = DEV[cell]['paths'][k]['#3_fill_ratio']['all']
        for z in ('median', 'min', 'share_ge60', 'n_days'):
            cmp_dev += 1
            if dv['inc'][z] != y[z]:
                res['mismatch_dev'].append([cell, k, z, dv['inc'][z], y[z]])
        res['cells'][cell]['paths'][k] = dict(flags={q: [ok3(a['inc'][q]), ok3(a['exc'][q])] for q in Q3}, near={q: [near(a['inc'][q]), near(a['exc'][q])] for q in Q3},
                                              dev_flag=[ok3(dv['inc']), ok3(dv['exc'])], dev_near=[near(dv['inc']), near(dv['exc'])], pass4=bool(hp['pass']), p6=p6)
        del r, lg, w; gc.collect()
    print(cell, f'{time.time() - t0:.0f}s', flush=True)
allk = [R.pkey(c, s) for c, s in R.PATHS]; J12 = [R.pkey(c, s) for c, s in R.JUDGE_PATHS]; K1 = [k for k in allk if k.startswith('100萬')]
it = [(v['gid'], k, p) for v in res['cells'].values() for k, p in v['paths'].items()]
chg = lambda q, ks: [[g, k, *p['flags'][q]] for g, k, p in it if k in ks and p['flags'][q][0] != p['flags'][q][1]]
chd = lambda ks: [[g, k, *p['dev_flag']] for g, k, p in it if k in ks and p['dev_flag'][0] != p['dev_flag'][1]]
res['summary'] = dict(
    n_compared_full=cmp_full, n_mismatch_full=len(res['mismatch_full']), n_compared_dev=cmp_dev, n_mismatch_dev=len(res['mismatch_dev']),
    judge_flag_changed=chg('all', J12), pre_era_changed=chg('pre_2020_10_26', J12), post_era_changed=chg('from_2020_10_26', J12), note100_changed=chg('all', K1),
    dev_judge_changed=chd(J12), dev_100_changed=chd(K1),
    post_era_fail_cells={nm: sorted({g for g, k, p in it if k in J12 and not p['flags']['from_2020_10_26'][i]}) for i, nm in enumerate(('inc', 'exc'))},
    dev_100_fail_cells={nm: sorted({g for g, k, p in it if k in K1 and not p['dev_flag'][i]}) for i, nm in enumerate(('inc', 'exc'))},
    nearest_judge_exc=sorted([p['near']['all'][1]['days_over'], p['near']['all'][1]['median'], g, k] for g, k, p in it if k in J12)[:8],
    lowest_median_exc=sorted([p['near']['all'][1]['median'], g, k] for g, k, p in it if k in J12)[:5],
    cost_over_raw=[res['cost_over_raw_min'], res['cost_over_raw_max']], runtime_s=round(time.time() - t0, 1))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(res['summary'], ensure_ascii=False, indent=1))
